"""
NyayaCore – Chat Routes (SSE Streaming + HITL Approval)
========================================================
POST /chat/stream  – Run LangGraph, stream token updates via SSE
POST /chat/approve – Resume a paused HITL interrupt thread
GET  /chat/threads – List per-officer thread history from audit log
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.auth.models import insert_audit_log
from app.auth.security import OfficerDep, require_tier_2
from app.config import allowed_tiers_for, get_agency_profile, get_settings
from app.db import get_db_conn
from app.export.packet_bundler import build_investigation_packet
from app.security.pii_redactor import redact_pii

log = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None)
    case_ref: str | None = Field(default=None)


class ApproveRequest(BaseModel):
    thread_id: str
    status: str = Field(..., pattern="^(approved|rejected)$")
    edited_text: str | None = None


class PacketExportRequest(BaseModel):
    thread_id: str
    fir_ref: str | None = None
    suspect_name: str | None = None
    edited_draft: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _sanitize(text: str) -> str:
    """Strip control characters to prevent prompt injection."""
    return "".join(c for c in text if c >= " " or c in "\n\t").strip()


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


# ---------------------------------------------------------------------------
# POST /chat/stream
# ---------------------------------------------------------------------------
@router.post("/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    officer: OfficerDep,
):
    """
    Stream NyayaCore LangGraph output as Server-Sent Events.

    SSE event types:
      • {"type":"token",        "data":"..."}
      • {"type":"done",         "citations":[...], "abstained":bool, "thread_id":"..."}
      • {"type":"hitl_required","draft":"...", "citations":[...], "thread_id":"..."}
      • {"type":"error",        "detail":"..."}
    """
    query = _sanitize(body.query)
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    thread_id = body.thread_id or str(uuid.uuid4())
    # Graph is stored on app.state by the lifespan
    graph = request.app.state.graph

    profile = get_agency_profile()
    agency_name = profile.get("agency_name", "")

    initial_state = {
        "service_id":         officer.service_id,
        "unit_id":            officer.unit_id,
        "clearance_tier":     officer.clearance_tier,
        "allowed_tiers":      allowed_tiers_for(officer.clearance_tier),
        "thread_id":          thread_id,
        "query":              query,
        "normalized_query":   query,
        "is_hinglish":        False,
        "intent":             "",
        "extracted_codes":    [],
        "fir_ref":            body.case_ref or None,
        "agency_name":        agency_name,
        "retrieved_chunks":   [],
        "max_rerank_score":   0.0,
        "abstained":          False,
        "draft_response":     "",
        "verified_citations": [],
        "unverified_citations": [],
        "hitl_required":      False,
        "hitl_status":        None,
        "hitl_edited_text":   None,
        "exported_path":      None,
        "messages":           [],
    }

    config = {"configurable": {"thread_id": thread_id}}

    # Upsert thread metadata immediately so GET /chat/threads always finds new conversations
    _upsert_thread(
        thread_id=thread_id,
        service_id=officer.service_id,
        title=query[:80],
        intent="",
        fir_ref=body.case_ref or "",
    )

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            final_values: dict = {}

            async for chunk in graph.astream(
                initial_state, config=config, stream_mode="updates"
            ):
                for node_name, update in chunk.items():
                    if node_name == "__interrupt__" or not isinstance(update, dict):
                        continue
                    log.debug("Node update: %s keys=%s", node_name, list(update.keys()))
                    final_values.update(update)

                    if node_name == "router" and update.get("intent"):
                        _upsert_thread(
                            thread_id=thread_id,
                            service_id=officer.service_id,
                            title=query[:80],
                            intent=update["intent"],
                            fir_ref=body.case_ref or "",
                        )

                    if node_name == "abstain":
                        draft = update.get("draft_response", "")
                        yield _sse({"type": "token", "data": draft})

                    elif node_name == "generator":
                        draft = update.get("draft_response", "")
                        # Word-by-word emission for smooth streaming UX
                        words = draft.split(" ")
                        for i, word in enumerate(words):
                            token = word + ("" if i == len(words) - 1 else " ")
                            yield _sse({"type": "token", "data": token})
                            await asyncio.sleep(0.008)

            # Check if graph paused at a HITL interrupt
            graph_state = await graph.aget_state(config)

            if graph_state.next:
                sv = graph_state.values
                yield _sse({
                    "type":      "hitl_required",
                    "draft":     sv.get("draft_response", ""),
                    "citations": sv.get("verified_citations", []),
                    "thread_id": thread_id,
                })
                return

            # Normal completion
            yield _sse({
                "type":        "done",
                "citations":   final_values.get("verified_citations", []),
                "abstained":   bool(final_values.get("abstained", False)),
                "intent":      final_values.get("intent", ""),
                "is_hinglish": bool(final_values.get("is_hinglish", False)),
                "thread_id":   thread_id,
            })

        except Exception as exc:
            log.exception("Stream error thread=%s: %s", thread_id, exc)
            yield _sse({"type": "error", "detail": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no",
            "Connection":       "keep-alive",
        },
    )


# ---------------------------------------------------------------------------
# POST /chat/approve
# ---------------------------------------------------------------------------
@router.post("/approve", dependencies=[Depends(require_tier_2)])
async def approve_hitl(body: ApproveRequest, request: Request, officer: OfficerDep):
    """Resume a HITL-paused LangGraph thread. Tier-2 or above required."""
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": body.thread_id}}

    try:
        result = await graph.ainvoke(
            Command(resume={"status": body.status, "edited_text": body.edited_text or ""}),
            config,
        )
        return {
            "thread_id":    body.thread_id,
            "hitl_status":  body.status,
            "exported_path": result.get("exported_path"),
        }
    except Exception as exc:
        log.exception("HITL approval failed thread=%s: %s", body.thread_id, exc)
        raise HTTPException(status_code=500, detail=f"HITL resume failed: {exc}") from exc


def _ensure_threads_table(conn) -> None:
    """Ensure the dedicated threads metadata table exists."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS threads (
            thread_id  TEXT PRIMARY KEY,
            service_id TEXT NOT NULL,
            title      TEXT NOT NULL,
            intent     TEXT DEFAULT '',
            fir_ref    TEXT DEFAULT '',
            updated_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
        """
    )


def _upsert_thread(
    thread_id: str,
    service_id: str,
    title: str,
    intent: str,
    fir_ref: str,
) -> None:
    """Upsert thread metadata so GET /chat/threads always reflects new queries."""
    conn = get_db_conn()
    _ensure_threads_table(conn)
    conn.execute(
        """
        INSERT INTO threads (thread_id, service_id, title, intent, fir_ref, updated_at)
        VALUES (?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        ON CONFLICT(thread_id) DO UPDATE SET
            updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
            intent = COALESCE(NULLIF(excluded.intent, ''), threads.intent),
            fir_ref = COALESCE(NULLIF(excluded.fir_ref, ''), threads.fir_ref)
        """,
        (thread_id, service_id, title[:80], intent or "", fir_ref or ""),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# GET /chat/threads
# ---------------------------------------------------------------------------
@router.get("/threads")
async def list_threads(officer: OfficerDep):
    """Return recent thread metadata from the threads table for the sidebar."""
    conn = get_db_conn()
    _ensure_threads_table(conn)
    rows = conn.execute(
        """
        SELECT thread_id, intent, title AS preview, updated_at AS last_ts
        FROM threads
        WHERE service_id = ?
        ORDER BY updated_at DESC
        LIMIT 50
        """,
        (officer.service_id,),
    ).fetchall()

    return [
        {
            "thread_id": r["thread_id"],
            "intent":    r["intent"],
            "preview":   (r["preview"] or "")[:80],
            "last_ts":   r["last_ts"],
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# GET /chat/threads/{thread_id}
# ---------------------------------------------------------------------------
@router.get("/threads/{thread_id}")
async def get_thread_history(thread_id: str, request: Request, officer: OfficerDep):
    """
    Return saved messages for a given thread_id from LangGraph checkpoints
    (falling back to audit_logs if no checkpoint exists).
    """
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}
    state = await graph.aget_state(config)

    messages: list[dict] = []
    if state and state.values:
        sv = state.values
        if sv.get("service_id") and sv.get("service_id") != officer.service_id:
            raise HTTPException(status_code=403, detail="Access denied to this thread.")
        if sv.get("query"):
            messages.append({"role": "user", "content": sv["query"]})
        if sv.get("draft_response"):
            messages.append({
                "role": "assistant",
                "content": sv["draft_response"],
                "citations": sv.get("verified_citations", []),
                "abstained": bool(sv.get("abstained", False)),
            })

    if not messages:
        conn = get_db_conn()
        rows = conn.execute(
            """
            SELECT query_text, verified_citations, abstained
            FROM audit_logs
            WHERE service_id = ? AND thread_id = ? AND query_text IS NOT NULL
            ORDER BY id ASC
            """,
            (officer.service_id, thread_id),
        ).fetchall()
        for r in rows:
            messages.append({"role": "user", "content": r["query_text"]})
            messages.append({
                "role": "assistant",
                "content": "(Historical consultation — see audit log for details.)",
                "citations": json.loads(r["verified_citations"] or "[]"),
                "abstained": bool(r["abstained"]),
            })

    return {"thread_id": thread_id, "messages": messages}


# ---------------------------------------------------------------------------
# POST /chat/export-packet
# ---------------------------------------------------------------------------
@router.post("/export-packet", dependencies=[Depends(require_tier_2)])
async def export_investigation_packet(
    body: PacketExportRequest,
    request: Request,
    officer: OfficerDep,
):
    """
    Generate a .zip bundle containing 3 court-ready .docx templates
    (Sec 35(3) Notice, Sec 94 Summons, Sec 105 Seizure Checklist).
    Restricted to tier_2_io and tier_3_command (403 for tier_1_beat).
    """
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": body.thread_id}}
    state = await graph.aget_state(config)
    sv = state.values if (state and state.values) else {}

    profile = get_agency_profile()
    codes = sv.get("extracted_codes") or []
    offense_sections = ", ".join(c.replace("_", " ") for c in codes) if codes else "Applicable BNS / BNSS / BSA Sections"

    case_context = {
        "agency_name": profile.get("agency_name", "Law Enforcement Agency"),
        "unit_code": profile.get("unit_code", officer.unit_id),
        "service_id": officer.service_id,
        "thread_id": body.thread_id,
        "fir_ref": body.fir_ref or sv.get("fir_ref") or "[FIR Reference To Be Assigned]",
        "suspect_name": body.suspect_name or "[Suspect / Recipient Name]",
        "offense_sections": offense_sections,
        "draft_body": body.edited_draft or sv.get("draft_response") or "",
    }

    try:
        zip_path = await asyncio.to_thread(build_investigation_packet, case_context)
        conn = get_db_conn()
        insert_audit_log(
            conn,
            service_id=officer.service_id,
            unit_id=officer.unit_id,
            clearance_tier=officer.clearance_tier,
            thread_id=body.thread_id,
            intent="packet_exported",
            query_text=f"Investigation packet exported ({case_context['fir_ref']})",
            abstained=0,
            hitl_status="packet_exported",
            exported_path=str(zip_path),
        )
        return FileResponse(
            path=str(zip_path),
            media_type="application/zip",
            filename=zip_path.name,
        )
    except Exception as exc:
        log.exception("Packet export failed thread=%s: %s", body.thread_id, exc)
        raise HTTPException(status_code=500, detail=f"Packet export failed: {exc}") from exc


# ---------------------------------------------------------------------------
# GET /chat/threads/{thread_id}/export-anonymized
# ---------------------------------------------------------------------------
@router.get("/threads/{thread_id}/export-anonymized", dependencies=[Depends(require_tier_2)])
async def export_anonymized_thread(
    thread_id: str,
    request: Request,
    officer: OfficerDep,
    extra_names: str | None = None,
):
    """
    Scrub all PII from a thread's message history and return an anonymized
    Markdown case study payload for training or legal review.
    """
    history = await get_thread_history(thread_id=thread_id, request=request, officer=officer)
    messages = history.get("messages", [])
    if not messages:
        raise HTTPException(status_code=404, detail="No messages found for this thread.")

    names_list = [n.strip() for n in (extra_names or "").split(",") if n.strip()]
    total_counts: dict[str, int] = {
        "aadhaar": 0,
        "pan": 0,
        "phone": 0,
        "bank_account": 0,
        "ifsc": 0,
        "email": 0,
        "person": 0,
        "address": 0,
    }

    md_lines = [
        "# NyayaCore Anonymized Case Study",
        f"- **Thread ID:** `{thread_id}`",
        f"- **Exported By Clearance Tier:** `{officer.clearance_tier}`",
        "",
        "---",
        "",
    ]
    sanitized_messages = []
    for msg in messages:
        clean_text, counts = redact_pii(msg.get("content", ""), extra_names=names_list)
        for k, v in counts.items():
            total_counts[k] = total_counts.get(k, 0) + v
        sanitized_messages.append({"role": msg["role"], "content": clean_text})
        role_label = "Investigating Officer" if msg["role"] == "user" else "NyayaCore Legal Assistant"
        md_lines.append(f"### {role_label}")
        md_lines.append(clean_text)
        md_lines.append("")

    sanitized_transcript = "\n".join(md_lines)

    conn = get_db_conn()
    insert_audit_log(
        conn,
        service_id=officer.service_id,
        unit_id=officer.unit_id,
        clearance_tier=officer.clearance_tier,
        thread_id=thread_id,
        intent="anonymized_export",
        query_text=f"Anonymized case study exported (masked={sum(total_counts.values())})",
        abstained=0,
        hitl_status="anonymized_export",
    )

    return {
        "thread_id": thread_id,
        "sanitized_transcript": sanitized_transcript,
        "messages": sanitized_messages,
        "redaction_summary": total_counts,
    }


def _delete_checkpoints_for_threads(thread_ids: list[str]) -> None:
    """Remove LangGraph checkpoint rows for the given thread IDs."""
    if not thread_ids:
        return
    import sqlite3

    ckpt_path = get_settings().checkpoints_db_path
    if not ckpt_path.exists():
        return

    conn = sqlite3.connect(str(ckpt_path), timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        existing_tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        placeholders = ",".join("?" * len(thread_ids))
        for tbl in ("checkpoints", "checkpoint_blobs", "checkpoint_writes", "writes"):
            if tbl in existing_tables:
                conn.execute(
                    f"DELETE FROM {tbl} WHERE thread_id IN ({placeholders})",
                    thread_ids,
                )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# DELETE /chat/threads/{thread_id}
# ---------------------------------------------------------------------------
@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: str,
    request: Request,
    officer: OfficerDep,
):
    """
    Delete a consultation thread from the threads table and LangGraph checkpoints.
    Scoped to the requesting officer's service_id unless tier_3_command.
    """
    conn = get_db_conn()
    _ensure_threads_table(conn)
    is_admin = officer.clearance_tier == "tier_3_command"

    if not is_admin:
        owner_row = conn.execute(
            "SELECT service_id FROM threads WHERE thread_id = ? LIMIT 1",
            (thread_id,),
        ).fetchone()
        if owner_row and owner_row["service_id"] != officer.service_id:
            raise HTTPException(status_code=403, detail="Access denied to delete this thread.")

        graph = request.app.state.graph
        state = await graph.aget_state({"configurable": {"thread_id": thread_id}})
        if state and state.values:
            sv_owner = state.values.get("service_id")
            if sv_owner and sv_owner != officer.service_id:
                raise HTTPException(status_code=403, detail="Access denied to delete this thread.")

        conn.execute(
            "DELETE FROM threads WHERE thread_id = ? AND service_id = ?",
            (thread_id, officer.service_id),
        )
    else:
        conn.execute("DELETE FROM threads WHERE thread_id = ?", (thread_id,))

    conn.commit()
    await asyncio.to_thread(_delete_checkpoints_for_threads, [thread_id])
    return {"status": "deleted", "thread_id": thread_id}


# ---------------------------------------------------------------------------
# DELETE /chat/threads
# ---------------------------------------------------------------------------
@router.delete("/threads")
async def clear_all_threads(officer: OfficerDep):
    """
    Clear all saved threads from the threads table and LangGraph checkpoints
    belonging to the current officer.
    """
    conn = get_db_conn()
    _ensure_threads_table(conn)
    rows = conn.execute(
        "SELECT DISTINCT thread_id FROM threads WHERE service_id = ?",
        (officer.service_id,),
    ).fetchall()
    thread_ids = [r["thread_id"] for r in rows if r["thread_id"]]

    conn.execute("DELETE FROM threads WHERE service_id = ?", (officer.service_id,))
    conn.commit()

    await asyncio.to_thread(_delete_checkpoints_for_threads, thread_ids)
    return {"status": "cleared"}
