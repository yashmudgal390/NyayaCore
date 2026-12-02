"""
NyayaCore – LangGraph Node Implementations
==========================================
All 8 nodes of the law enforcement RAG state machine.
Each node is a pure function: (state) -> state_patch dict.

Node order:
  1. deterministic_router      (~5 ms, zero LLM)
  2. hybrid_retriever           (~40 ms, pre-filtered RBAC)
  3. abstain_node               (early exit when no good context)
  4. single_pass_generator      (4–12s SSE stream)
  5. citation_verifier          (~5 ms, deterministic post-audit)
  6. hitl_review_gate           (LangGraph interrupt())
  7. export_node                (docx export)
  8. error_node                 (graceful error handling)
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone, date
from pathlib import Path

from langgraph.types import interrupt

from app.config import EXPORTS_DIR, get_settings, allowed_tiers_for
from app.auth.models import insert_audit_log
from app.db import get_db_conn
from app.graph.state import LawEnforcementState
from app.llm.cpu_runtime import LEGAL_DRAFT_SYSTEM_PROMPT, SYSTEM_PROMPT, get_llm
from app.retrieval.hybrid_engine import hybrid_retrieve

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex patterns for deterministic router
# ---------------------------------------------------------------------------
_CODE_PATTERN = re.compile(
    r"""
    \b(?:
        BNS\s*\d+[A-Z]?(?:\s*\(\d+\))?
      | BNSS\s*\d+[A-Z]?(?:\s*\(\d+\))?
      | BSA\s*\d+[A-Z]?(?:\s*\(\d+\))?
      | IPC\s*\d+[A-Z]?(?:\s*\(\d+\))?
      | CrPC\s*\d+[A-Z]?(?:\s*\(\d+\))?
      | IEA\s*\d+[A-Z]?(?:\s*\(\d+\))?
      | SO[\-\s]?\d+
      | Section\s+\d+[A-Z]?(?:\s*\(\d+\))?(?:\s+(?:BNS|BNSS|BSA|IPC|CrPC|IEA))?
    )\b
    """,
    re.IGNORECASE | re.VERBOSE,
)

_DRAFT_KEYWORDS = re.compile(
    r"\b(draft|notice|memo|fir|challan|chargesheet|summons|warrant|order|format)\b",
    re.IGNORECASE,
)
_SOP_KEYWORDS = re.compile(
    r"\b(sop|checklist|procedure|protocol|standing\s+order|how\s+to|steps\s+for)\b",
    re.IGNORECASE,
)
_CITATION_TAG = re.compile(r"\[(?:DOC_ID:)?([A-Za-z0-9_-]+):p(\d+)\]")

# ---------------------------------------------------------------------------
# Deterministic Hinglish -> Legal English Normalizer (<2 ms, zero LLM)
# ---------------------------------------------------------------------------
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_MARKERS_RE = re.compile(
    r"\b("
    r"hai|hain|hui|hua|huye|ki|ka|ke|se|ko|mein|me|par|pe|aur|ya|kya|"
    r"kaunsa|kaunsi|kaunse|lagega|lagegi|jagah|ab|karna|karne|karni|chahiye|batao|likho|gaye|"
    r"chori|chheen|chheena|jhapat|dhokhadhadi|thagi|jaalsazi|nakli|marpeet|chot|hamla|"
    r"hatya|katal|apaharan|lapata|dhamki|dhamkana|giraftari|pakadna|talashi|zapti|"
    r"bayan|gawah|saboot|paise|saza|jurmana|dhara|dakaiti|gambhir"
    r")\b",
    re.IGNORECASE,
)

_HINDI_STOPWORDS = {
    "hai", "hain", "hui", "hua", "huye", "ki", "ka", "ke", "ko", "se",
    "mein", "me", "par", "pe", "aur", "ya", "kya", "kaunsa", "kaunsi",
    "kaunse", "lagega", "lagegi", "lagta", "jagah", "badle", "ab",
    "karna", "karne", "karni", "chahiye", "tha", "thi", "the", "ek",
    "koi", "usne", "mujhe", "batao", "samjhao", "likho", "bana", "do",
    "de", "gaye", "karo",
}

_PHRASE_EXPANSIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bonline\s+fraud\b", re.IGNORECASE), "cyber financial fraud bank account freeze lien SOP"),
    (re.compile(r"\bpaise\s+kat\b", re.IGNORECASE), "cyber financial fraud bank account freeze lien SOP"),
    (re.compile(r"\baccount\s+freeze\b", re.IGNORECASE), "cyber financial fraud bank account freeze lien SOP"),
    (re.compile(r"\bhit\s+and\s+run\b", re.IGNORECASE), "negligence hit and run rash driving BNS 106 281 IPC 304A 279"),
    (re.compile(r"\brash\s+driving\b", re.IGNORECASE), "negligence hit and run rash driving BNS 106 281 IPC 304A 279"),
    (re.compile(r"\bgambhir\s+chot\b", re.IGNORECASE), "grievous hurt BNS 117 IPC 325"),
    (re.compile(r"\bzero\s+fir\b", re.IGNORECASE), "cognizable Zero FIR BNSS 173 CrPC 154"),
]

_TERM_EXPANSIONS: dict[str, str] = {
    "chori": "theft BNS 303 IPC 378 379",
    "चोरी": "theft BNS 303 IPC 378 379",
    "snatching": "snatching BNS 304 IPC 356",
    "chheen": "snatching BNS 304 IPC 356",
    "chheena": "snatching BNS 304 IPC 356",
    "jhapat": "snatching BNS 304 IPC 356",
    "स्नैचिंग": "snatching BNS 304 IPC 356",
    "loot": "robbery dacoity BNS 309 310 IPC 392 395",
    "dacoity": "robbery dacoity BNS 309 310 IPC 392 395",
    "dakaiti": "robbery dacoity BNS 309 310 IPC 392 395",
    "लूट": "robbery dacoity BNS 309 310 IPC 392 395",
    "dhokhadhadi": "cheating fraud BNS 318 IPC 420",
    "thagi": "cheating fraud BNS 318 IPC 420",
    "fraud": "cheating fraud BNS 318 IPC 420",
    "धोखाधड़ी": "cheating fraud BNS 318 IPC 420",
    "jaalsazi": "forgery false document BNS 336 IPC 463 465",
    "nakli": "forgery false document BNS 336 IPC 463 465",
    "forgery": "forgery false document BNS 336 IPC 463 465",
    "marpeet": "voluntarily causing hurt assault BNS 115 130 IPC 323 351",
    "chot": "voluntarily causing hurt assault BNS 115 130 IPC 323 351",
    "hamla": "voluntarily causing hurt assault BNS 115 130 IPC 323 351",
    "मारपीट": "voluntarily causing hurt assault BNS 115 130 IPC 323 351",
    "grievous": "grievous hurt BNS 117 IPC 325",
    "accident": "negligence hit and run rash driving BNS 106 281 IPC 304A 279",
    "hatya": "murder culpable homicide BNS 101 103 IPC 300 302",
    "katal": "murder culpable homicide BNS 101 103 IPC 300 302",
    "murder": "murder culpable homicide BNS 101 103 IPC 300 302",
    "हत्या": "murder culpable homicide BNS 101 103 IPC 300 302",
    "apaharan": "kidnapping missing person BNS 137 SOP",
    "kidnapping": "kidnapping missing person BNS 137 SOP",
    "lapata": "kidnapping missing person BNS 137 SOP",
    "missing": "kidnapping missing person BNS 137 SOP",
    "अपहरण": "kidnapping missing person BNS 137 SOP",
    "dhamki": "criminal intimidation threat BNS 351 IPC 503 506",
    "dhamkana": "criminal intimidation threat BNS 351 IPC 503 506",
    "धमकी": "criminal intimidation threat BNS 351 IPC 503 506",
    "giraftari": "arrest procedure notice BNSS 35 CrPC 41 41A",
    "arrest": "arrest procedure notice BNSS 35 CrPC 41 41A",
    "pakadna": "arrest procedure notice BNSS 35 CrPC 41 41A",
    "गिरफ्तारी": "arrest procedure notice BNSS 35 CrPC 41 41A",
    "fir": "cognizable Zero FIR BNSS 173 CrPC 154",
    "forensic": "forensic expert crime scene BNSS 176",
    "remand": "custody remand chargesheet timeline BNSS 187 193",
    "chargesheet": "custody remand chargesheet timeline BNSS 187 193",
    "challan": "custody remand chargesheet timeline BNSS 187 193",
    "talashi": "search seizure videography BNSS 105 185 CrPC 100 165",
    "search": "search seizure videography BNSS 105 185 CrPC 100 165",
    "zapti": "search seizure videography BNSS 105 185 CrPC 100 165",
    "seizure": "search seizure videography BNSS 105 185 CrPC 100 165",
    "बरामदगी": "search seizure videography BNSS 105 185 CrPC 100 165",
    "bayan": "witness examination statement BNSS 180 CrPC 161",
    "statement": "witness examination statement BNSS 180 CrPC 161",
    "gawah": "witness examination statement BNSS 180 CrPC 161",
    "saboot": "electronic digital evidence certificate BSA 63 IEA 65B",
    "electronic": "electronic digital evidence certificate BSA 63 IEA 65B",
    "cctv": "electronic digital evidence certificate BSA 63 IEA 65B",
    "cdr": "electronic digital evidence certificate BSA 63 IEA 65B",
    "hash": "electronic digital evidence certificate BSA 63 IEA 65B",
    "65b": "electronic digital evidence certificate BSA 63 IEA 65B",
    "cyber": "cyber financial fraud bank account freeze lien SOP",
    "upi": "cyber financial fraud bank account freeze lien SOP",
    "saza": "punishment imprisonment fine",
    "punishment": "punishment imprisonment fine",
    "jurmana": "punishment imprisonment fine",
    "dhara": "section",
    "section": "section",
}

_TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+")


def _normalize_hinglish_query(query: str, codes: list[str]) -> tuple[str, bool]:
    """
    Detect Hindi/Hinglish markers, strip grammatical stopwords, expand
    policing terms into statutory English, and preserve extracted codes.
    """
    is_hinglish = bool(_DEVANAGARI_RE.search(query) or _HINGLISH_MARKERS_RE.search(query))
    working = query

    extra_tokens: list[str] = []
    has_cyber_phrase = False
    for pattern, expansion in _PHRASE_EXPANSIONS:
        if pattern.search(working):
            extra_tokens.extend(expansion.split())
            has_cyber_phrase = True

    is_cyber_query = has_cyber_phrase or bool(re.search(r"\b(cyber|upi)\b", working, re.IGNORECASE))

    out_tokens: list[str] = []
    for tok in _TOKEN_RE.findall(working):
        low = tok.lower()
        if low in _HINDI_STOPWORDS:
            continue
        if low == "fraud" and is_cyber_query:
            continue
        if low in _TERM_EXPANSIONS:
            out_tokens.extend(_TERM_EXPANSIONS[low].split())
        elif tok in _TERM_EXPANSIONS:
            out_tokens.extend(_TERM_EXPANSIONS[tok].split())
        elif not _DEVANAGARI_RE.search(tok):
            out_tokens.append(tok)

    out_tokens.extend(extra_tokens)
    for code in codes:
        out_tokens.extend(code.replace("_", " ").split())

    # Deduplicate preserving order (case-insensitive check)
    seen: set[str] = set()
    deduped: list[str] = []
    for t in out_tokens:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(t)

    normalized = " ".join(deduped).strip() or query
    return normalized, is_hinglish


# ---------------------------------------------------------------------------
# Node 1 – deterministic_router
# ---------------------------------------------------------------------------
def deterministic_router(state: LawEnforcementState) -> dict:
    """
    Zero-LLM classifier. Extracts statutory codes via regex, normalizes
    Hindi/Hinglish queries to statutory English, and classifies intent as:
      statutory_lookup | sop_checklist | legal_draft

    Downgrades 'legal_draft' to 'statutory_lookup' for tier_1_beat officers.
    """
    query = state["query"]

    # Extract statutory codes
    codes = list({m.group(0).upper().replace(" ", "_") for m in _CODE_PATTERN.finditer(query)})

    # Normalize Hindi/Hinglish for retrieval
    normalized_query, is_hinglish = _normalize_hinglish_query(query, codes)

    # Classify intent
    if _DRAFT_KEYWORDS.search(query):
        intent = "legal_draft"
    elif _SOP_KEYWORDS.search(query):
        intent = "sop_checklist"
    else:
        intent = "statutory_lookup"

    # Downgrade legal_draft for tier_1_beat
    if intent == "legal_draft" and state["clearance_tier"] == "tier_1_beat":
        log.info(
            "Intent downgraded: legal_draft → statutory_lookup (tier_1_beat restriction)"
        )
        intent = "statutory_lookup"

    log.info(
        "Router: intent=%s is_hinglish=%s codes=%s normalized=%r",
        intent,
        is_hinglish,
        codes,
        normalized_query,
    )
    return {
        "intent": intent,
        "extracted_codes": codes,
        "normalized_query": normalized_query,
        "is_hinglish": is_hinglish,
        "abstained": False,
        "hitl_required": False,
        "hitl_status": None,
        "exported_path": None,
        "draft_response": "",
        "verified_citations": [],
        "unverified_citations": [],
    }


# ---------------------------------------------------------------------------
# Node 2 – hybrid_retriever
# ---------------------------------------------------------------------------
def hybrid_retriever(state: LawEnforcementState) -> dict:
    """
    Runs RBAC-pre-filtered BM25 + dense hybrid search + RRF + FlashRank rerank
    using normalized_query so Hindi/Hinglish queries match English statutes.
    """
    conn = get_db_conn()
    search_query = state.get("normalized_query") or state["query"]
    chunks = hybrid_retrieve(
        conn=conn,
        query=search_query,
        allowed_tiers=state["allowed_tiers"],
        extracted_sections=state.get("extracted_codes", []),
    )

    max_score = float(max((float(c.rerank_score) for c in chunks), default=0.0))
    return {
        "retrieved_chunks": [c.to_dict() for c in chunks],
        "max_rerank_score": max_score,
    }


# ---------------------------------------------------------------------------
# Node 3 – abstain_node (called when retrieval gate fails)
# ---------------------------------------------------------------------------
def abstain_node(state: LawEnforcementState) -> dict:
    """
    Skips LLM and returns a structured abstention response.
    Logged to audit as abstained=True.
    """
    msg = (
        "**Insufficient information found in the indexed legal documents "
        "for your query.**\n\n"
        "Please verify the query contains valid statutory references "
        "(BNS/BNSS/BSA section numbers or case-related keywords) or contact "
        "your Legal Cell for manual guidance."
    )
    log.info("Abstaining: max_rerank_score=%.4f", state.get("max_rerank_score", 0.0))

    _write_audit(state, abstained=True, hitl_status=None)
    return {"abstained": True, "draft_response": msg}


# ---------------------------------------------------------------------------
# Node 4 – single_pass_generator
# ---------------------------------------------------------------------------
def single_pass_generator(state: LawEnforcementState) -> dict:
    """
    Single LLM pass: generates a response grounded in top-4 retrieved chunks.
    Streaming tokens are handled at the API layer (SSE via chat_routes).
    Here we produce the full response string for state storage.
    """
    llm = get_llm()
    base_prompt = (
        LEGAL_DRAFT_SYSTEM_PROMPT
        if state.get("intent") == "legal_draft"
        else SYSTEM_PROMPT
    )

    retrieved = state.get("retrieved_chunks", [])
    allowed_tags = [f"[{c['doc_id']}:p{c['page_num']}]" for c in retrieved]

    if allowed_tags:
        tag_instruction = (
            "\n\nCITATION INSTRUCTION: Use ONLY these exact citation tags from the retrieved context: "
            + ", ".join(allowed_tags)
            + ". Do NOT invent other document IDs or placeholder tags like [DOC_ID:pXX]."
        )
    else:
        tag_instruction = ""

    hinglish_instruction = ""
    if state.get("is_hinglish"):
        hinglish_instruction = (
            "\n\nHINGLISH TRANSLATION RULE: The officer's query contains Hindi/Hinglish field terminology. "
            "First briefly acknowledge the translated legal offense/procedure in formal English, then provide "
            "the exact statutory provisions, IPC-to-BNS crosswalk, and punishment strictly from the retrieved "
            "context using the exact inline citation tags."
        )

    sys_prompt = base_prompt + tag_instruction + hinglish_instruction

    query_text = state["query"]
    if state.get("intent") == "legal_draft":
        today_str = date.today().isoformat()
        fir_val = state.get("fir_ref") or "[FIR Reference Not Provided / To be assigned]"
        srv_id = state.get("service_id", "IO-OFFICER")
        unit_val = f"{state.get('unit_id', 'UNIT-01')} — {state.get('agency_name', 'Law Enforcement Agency')}"

        meta_lines = [
            f"Official Date: {today_str}",
            f"FIR/Case Reference: {fir_val}",
            f"Issuing Officer Service ID: {srv_id}",
            f"Unit / Headquarters: {unit_val}",
        ]
        query_text = "\n".join(meta_lines) + "\n\nOfficer Request / Case Facts:\n" + query_text

    response = llm.generate(
        query=query_text,
        context_chunks=retrieved,
        system_prompt=sys_prompt,
    )
    log.info("Generator: produced %d chars", len(response))
    return {"draft_response": response}


# ---------------------------------------------------------------------------
# Node 5 – citation_verifier
# ---------------------------------------------------------------------------
def citation_verifier(state: LawEnforcementState) -> dict:
    """
    Deterministic post-generation audit:
    - Extracts all [DOC_ID:pXX] tags from draft_response.
    - Verifies each tag exists in retrieved_chunks.
    - Replaces unverified tags with [UNVERIFIED_REF] + warning.
    - If LLM omitted or misformatted tags but retrieval is high-confidence,
      auto-attaches top verified tags.
    No CPU retry loop.
    """
    draft = state["draft_response"]

    # Suppress all citations and strip tags when the model refuses due to insufficient info
    if "insufficient information" in draft.lower():
        cleaned_draft = _CITATION_TAG.sub("", draft).strip()
        log.info("CitationVerifier: refusal detected — suppressed all citation tags.")
        return {
            "draft_response": cleaned_draft,
            "verified_citations": [],
            "unverified_citations": [],
        }

    retrieved_ids = {
        f"{c['doc_id']}:p{c['page_num']}"
        for c in state.get("retrieved_chunks", [])
    }

    verified: list[str] = []
    unverified: list[str] = []
    patched_draft = draft

    for m in _CITATION_TAG.finditer(draft):
        doc_part = m.group(1)
        # In case the regex matched a DOC_ID: prefix or literal DOC_ID
        if doc_part == "DOC_ID":
            unverified.append(m.group(0))
            patched_draft = patched_draft.replace(
                m.group(0),
                "[UNVERIFIED_REF — invalid placeholder citation tag]",
            )
            continue

        tag_key = f"{doc_part}:p{m.group(2)}"
        full_tag = f"[{tag_key}]"
        raw_match = m.group(0)

        if tag_key in retrieved_ids:
            if full_tag not in verified:
                verified.append(full_tag)
            if raw_match != full_tag:
                patched_draft = patched_draft.replace(raw_match, full_tag)
        else:
            unverified.append(raw_match)
            patched_draft = patched_draft.replace(
                raw_match,
                "[UNVERIFIED_REF — citation not found in retrieved documents]",
            )

    # Auto-attach top retrieved chunks as verified citations if model missed them or used placeholders
    # but retrieval confidence was solid (max_rerank_score >= 0.28)
    max_score = float(state.get("max_rerank_score", 0.0))
    if len(verified) == 0 and max_score >= 0.28 and state.get("retrieved_chunks"):
        auto_cites = [
            f"[{c['doc_id']}:p{c['page_num']}]"
            for c in state["retrieved_chunks"][:2]
        ]
        verified.extend(auto_cites)
        log.info("CitationVerifier: auto-attached high-confidence citations: %s", verified)

    # Deduplicate while preserving order
    verified = list(dict.fromkeys(verified))

    if unverified:
        patched_draft += (
            "\n\n> ⚠️ **Warning:** One or more citations could not be verified "
            "against the retrieved document set. Review before use."
        )

    log.info(
        "CitationVerifier: verified=%d unverified=%d",
        len(verified),
        len(unverified),
    )
    return {
        "draft_response": patched_draft,
        "verified_citations": verified,
        "unverified_citations": unverified,
    }


# ---------------------------------------------------------------------------
# Node 6 – hitl_review_gate (LangGraph interrupt)
# ---------------------------------------------------------------------------
def hitl_review_gate(state: LawEnforcementState) -> dict:
    """
    Pauses execution via LangGraph interrupt() and waits for human review.
    The API layer emits an SSE event {type: 'hitl_required'} to the frontend.
    Resume is triggered by POST /chat/approve with Command(resume={...}).
    """
    # This interrupt() call checkpoints state and pauses the graph.
    # When resumed, `approval` will contain the dict passed to Command(resume=...).
    approval: dict = interrupt(
        {
            "type": "hitl_required",
            "draft": state["draft_response"],
            "citations": state["verified_citations"],
            "intent": state["intent"],
            "thread_id": state["thread_id"],
        }
    )

    hitl_status = approval.get("status", "rejected")
    edited_text = approval.get("edited_text", state["draft_response"])

    log.info("HITL decision: %s for thread=%s", hitl_status, state["thread_id"])

    return {
        "hitl_status": hitl_status,
        "hitl_edited_text": edited_text if hitl_status == "approved" else None,
        "draft_response": edited_text if hitl_status == "approved" else state["draft_response"],
    }


# ---------------------------------------------------------------------------
# Node 7 – export_node
# ---------------------------------------------------------------------------
def export_node(state: LawEnforcementState) -> dict:
    """
    Generates a formatted .docx legal notice/memo after HITL approval.
    Saves to data/exports/ and writes the final audit log entry.
    """
    if state.get("hitl_status") != "approved":
        _write_audit(state, abstained=False, hitl_status=state.get("hitl_status"))
        return {"exported_path": None}

    from docx import Document  # type: ignore
    from docx.shared import Pt
    from app.config import get_agency_profile

    profile = get_agency_profile()
    agency_name = profile.get("agency_name", "Law Enforcement Agency")
    unit_code = profile.get("unit_code", "")

    doc = Document()

    # Header
    doc.add_heading(f"{agency_name} — {unit_code}", level=1)
    doc.add_paragraph(
        f"Date: {datetime.now(timezone.utc).strftime('%d %B %Y')}"
    )
    doc.add_paragraph(f"Prepared by: {state['service_id']} | Unit: {state['unit_id']}")
    doc.add_paragraph(f"Thread ID: {state['thread_id']}")
    doc.add_paragraph("─" * 60)

    # Body
    text = state.get("hitl_edited_text") or state["draft_response"]
    for para in text.split("\n\n"):
        p = para.strip()
        if p.startswith("**") and p.endswith("**"):
            doc.add_heading(p.strip("*"), level=2)
        elif p:
            doc.add_paragraph(p)

    # Footer
    doc.add_paragraph("─" * 60)
    doc.add_paragraph("Verified Citations:")
    for citation in state.get("verified_citations", []):
        doc.add_paragraph(f"  • {citation}", style="List Bullet")

    doc.add_paragraph(
        "\nThis document was generated by NyayaCore and reviewed by an authorized officer. "
        "It must be verified against original statutory texts before official use."
    )

    # Save
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    filename = (
        f"{state['thread_id']}_{state['service_id']}_"
        f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.docx"
    )
    output_path = EXPORTS_DIR / filename
    doc.save(str(output_path))

    log.info("Exported docx: %s", output_path)
    _write_audit(state, abstained=False, hitl_status="approved", exported_path=str(output_path))

    return {"exported_path": str(output_path)}


# ---------------------------------------------------------------------------
# Shared audit writer
# ---------------------------------------------------------------------------
def _write_audit(
    state: LawEnforcementState,
    abstained: bool,
    hitl_status: str | None,
    exported_path: str | None = None,
) -> None:
    try:
        conn = get_db_conn()
        insert_audit_log(
            conn,
            service_id=state["service_id"],
            unit_id=state["unit_id"],
            clearance_tier=state["clearance_tier"],
            thread_id=state.get("thread_id"),
            intent=state.get("intent"),
            query_text=state.get("query"),
            retrieved_doc_ids=json.dumps(
                list({c["doc_id"] for c in state.get("retrieved_chunks", [])})
            ),
            verified_citations=json.dumps(state.get("verified_citations", [])),
            abstained=int(abstained),
            hitl_status=hitl_status,
            exported_path=exported_path,
        )
    except Exception as exc:
        log.error("Failed to write audit log: %s", exc)

