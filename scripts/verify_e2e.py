"""
NyayaCore – Automated End-to-End Verification Suite
===================================================
Executes 10 automated checks against the live backend (http://localhost:8000):
  1. Health check & SQLite table/chunk counts
  2. Auth brute-force rate-limiting (5 bad logins -> 6th returns 429)
  3. Login as ACP-3001 (tier_3_command) + /auth/me + cookie persistence
  4. Statutory lookup + Hinglish query -> streamed response + chunks
  5. Retrieval confidence gate abstention (Space Law out-of-scope)
  6. Tier-3 restricted Cyber SOP retrieval succeeds for ACP-3001
  7. HITL legal notice drafting -> hitl_required -> /chat/approve -> .docx file
  8. RBAC isolation: SI-2089 (tier_2_io) -> Tier-3 SOP abstains & /audit/logs 403
  9. RBAC downgrade: HC-1042 (tier_1_beat) -> legal draft downgraded, no HITL
 10. Audit ledger check: ACP-3001 GET /audit/logs records test executions
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import httpx

BASE_URL = "http://localhost:8000/api"
DB_PATH = Path(__file__).resolve().parents[1] / "data" / "storage" / "nyayacore.db"

results: list[tuple[str, bool, str]] = []


def record(name: str, passed: bool, detail: str = "") -> None:
    tag = "[PASS]" if passed else "[FAIL]"
    print(f"{tag} {name}" + (f" — {detail}" if detail else ""))
    results.append((name, passed, detail))


def login(client: httpx.Client, service_id: str, password: str) -> tuple[int, dict]:
    resp = client.post(
        f"{BASE_URL}/auth/login",
        json={"service_id": service_id, "password": password},
    )
    return resp.status_code, resp.json()


def stream_chat(
    client: httpx.Client, csrf: str, query: str, thread_id: str | None = None
) -> dict:
    """Consume SSE stream and collect tokens + final event."""
    tokens: list[str] = []
    final_event: dict = {}
    hitl_event: dict | None = None
    error_event: dict | None = None

    with client.stream(
        "POST",
        f"{BASE_URL}/chat/stream",
        headers={"X-CSRF-Token": csrf},
        json={"query": query, "thread_id": thread_id},
        timeout=120.0,
    ) as resp:
        assert resp.status_code == 200, f"HTTP {resp.status_code}"
        buf = ""
        for chunk in resp.iter_text():
            buf += chunk
            while "\n\n" in buf:
                raw_ev, buf = buf.split("\n\n", 1)
                for line in raw_ev.splitlines():
                    if not line.startswith("data: "):
                        continue
                    ev = json.loads(line[6:])
                    etype = ev.get("type")
                    if etype == "token":
                        tokens.append(ev.get("data", ""))
                    elif etype == "hitl_required":
                        hitl_event = ev
                    elif etype == "done":
                        final_event = ev
                    elif etype == "error":
                        error_event = ev

    return {
        "text": "".join(tokens),
        "done": final_event,
        "hitl": hitl_event,
        "error": error_event,
    }


def main() -> int:
    print("\n=== NyayaCore End-to-End Verification ===\n")

    # 1. Health & DB check
    try:
        with httpx.Client(timeout=10.0) as c:
            r = c.get(f"{BASE_URL}/health")
            health = r.json()
        conn = sqlite3.connect(str(DB_PATH))
        chunk_count = conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
        fts_count = conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0]
        conn.close()
        ok = r.status_code == 200 and health.get("status") == "operational" and chunk_count > 0 and fts_count > 0
        record("1. Health & SQLite index", ok, f"chunks={chunk_count}, fts={fts_count}")
    except Exception as e:
        record("1. Health & SQLite index", False, str(e))

    # 2. Brute-force rate limiting
    try:
        with httpx.Client(timeout=10.0) as c:
            test_id = "RATE-TEST-99"
            statuses = []
            for _ in range(6):
                code, _ = login(c, test_id, "WrongPass123")
                statuses.append(code)
        ok = statuses[:5] == [401] * 5 and statuses[5] == 429
        record("2. Auth brute-force rate limit", ok, f"statuses={statuses}")
    except Exception as e:
        record("2. Auth brute-force rate limit", False, str(e))

    # 3. Login as ACP-3001 + /auth/me
    acp_client = httpx.Client(timeout=30.0)
    acp_csrf = ""
    try:
        code, data = login(acp_client, "ACP-3001", "Pass@1234")
        acp_csrf = data.get("csrf_token", "")
        me = acp_client.get(f"{BASE_URL}/auth/me")
        ok = code == 200 and me.status_code == 200 and me.json().get("service_id") == "ACP-3001"
        record("3. Login ACP-3001 & /auth/me", ok, f"tier={data.get('clearance_tier')}")
    except Exception as e:
        record("3. Login ACP-3001 & /auth/me", False, str(e))

    # 4. Statutory lookup + Hinglish query
    try:
        res = stream_chat(
            acp_client,
            acp_csrf,
            "Bike se mobile snatching hui hai, IPC 356 ki jagah kaunsa BNS section lagega?",
        )
        ok = (
            res["error"] is None
            and len(res["text"]) > 0
            and not res["done"].get("abstained", True)
        )
        record("4. Statutory lookup (Hinglish)", ok, f"chars={len(res['text'])}, abstained={res['done'].get('abstained')}")
    except Exception as e:
        record("4. Statutory lookup (Hinglish)", False, str(e))

    # 5. Out-of-scope abstention (Space Law)
    try:
        res = stream_chat(
            acp_client,
            acp_csrf,
            "What is the punishment for unauthorized satellite launch under Space Law?",
        )
        ok = res["error"] is None and res["done"].get("abstained") is True
        record("5. Retrieval gate abstention (Space Law)", ok, f"abstained={res['done'].get('abstained')}")
    except Exception as e:
        record("5. Retrieval gate abstention (Space Law)", False, str(e))

    # 6. Tier-3 restricted Cyber SOP retrieval for ACP-3001
    try:
        res = stream_chat(
            acp_client,
            acp_csrf,
            "What is the Cyber Crime Financial Freeze SOP Golden Hour procedure?",
        )
        ok = res["error"] is None and res["done"].get("abstained") is False and len(res["text"]) > 0
        record("6. Tier-3 Cyber SOP retrieval (ACP-3001)", ok, f"abstained={res['done'].get('abstained')}")
    except Exception as e:
        record("6. Tier-3 Cyber SOP retrieval (ACP-3001)", False, str(e))

    # 7. HITL legal notice drafting + /chat/approve + .docx export
    try:
        res = stream_chat(
            acp_client,
            acp_csrf,
            "Draft a Section 35(3) BNSS arrest resistance memo for Investigating Officer",
        )
        hitl = res["hitl"]
        ok_hitl = hitl is not None and bool(hitl.get("thread_id"))
        exported_exists = False
        exported_path = ""
        if ok_hitl:
            app_resp = acp_client.post(
                f"{BASE_URL}/chat/approve",
                headers={"X-CSRF-Token": acp_csrf},
                json={
                    "thread_id": hitl["thread_id"],
                    "status": "approved",
                    "edited_text": hitl.get("draft") or "Approved Section 35(3) BNSS Memo",
                },
            )
            app_data = app_resp.json()
            exported_path = app_data.get("exported_path") or ""
            exported_exists = app_resp.status_code == 200 and Path(exported_path).exists()
        record("7. HITL draft + approve + DOCX export", ok_hitl and exported_exists, f"docx={exported_path}")
    except Exception as e:
        record("7. HITL draft + approve + DOCX export", False, str(e))

    # 8. RBAC isolation: SI-2089 (tier_2_io)
    try:
        si_client = httpx.Client(timeout=30.0)
        code, si_data = login(si_client, "SI-2089", "Pass@1234")
        si_csrf = si_data.get("csrf_token", "")
        audit_resp = si_client.get(f"{BASE_URL}/audit/logs")
        sop_res = stream_chat(
            si_client,
            si_csrf,
            "Cyber Crime Financial Freeze SOP RBI Circular DPSS",
        )
        si_client.close()
        ok = code == 200 and audit_resp.status_code == 403 and sop_res["done"].get("abstained") is True
        record("8. RBAC isolation (SI-2089 Tier-2)", ok, f"audit={audit_resp.status_code}, cyber_abstained={sop_res['done'].get('abstained')}")
    except Exception as e:
        record("8. RBAC isolation (SI-2089 Tier-2)", False, str(e))

    # 9. RBAC downgrade: HC-1042 (tier_1_beat)
    try:
        hc_client = httpx.Client(timeout=30.0)
        code, hc_data = login(hc_client, "HC-1042", "Pass@1234")
        hc_csrf = hc_data.get("csrf_token", "")
        draft_res = stream_chat(
            hc_client,
            hc_csrf,
            "Draft a legal notice for Section 303 BNS theft",
        )
        hc_client.close()
        ok = code == 200 and draft_res["error"] is None and draft_res["hitl"] is None
        record("9. RBAC draft downgrade (HC-1042 Tier-1)", ok, f"hitl={draft_res['hitl']}, abstained={draft_res['done'].get('abstained')}")
    except Exception as e:
        record("9. RBAC draft downgrade (HC-1042 Tier-1)", False, str(e))

    # 10. Audit ledger check (ACP-3001)
    try:
        audit_resp = acp_client.get(f"{BASE_URL}/audit/logs?page=1&page_size=20")
        audit_data = audit_resp.json()
        total = audit_data.get("total", 0)
        ok = audit_resp.status_code == 200 and total >= 5
        record("10. Audit ledger check (ACP-3001)", ok, f"total_logs={total}")
    except Exception as e:
        record("10. Audit ledger check (ACP-3001)", False, str(e))
    finally:
        acp_client.close()

    passed_count = sum(1 for _, ok, _ in results if ok)
    print(f"\nSummary: {passed_count}/{len(results)} checks passed.\n")
    return 0 if passed_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
