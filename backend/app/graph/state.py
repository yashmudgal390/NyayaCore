"""
NyayaCore – LangGraph State Definition
=======================================
Central TypedDict that flows through every node of the state machine.
"""
from __future__ import annotations

from typing import Annotated, Any, Optional
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class LawEnforcementState(TypedDict):
    # --- Officer context (set at graph entry) ---
    service_id: str
    unit_id: str
    clearance_tier: str
    allowed_tiers: list[str]

    # --- Query ---
    thread_id: str
    query: str                      # original query (may be Hindi/Hinglish)
    normalized_query: str           # English statutory search query for hybrid_retriever
    is_hinglish: bool               # True if Hindi/Hinglish tokens detected
    intent: str                     # statutory_lookup | sop_checklist | legal_draft
    extracted_codes: list[str]      # e.g. ["BNS 303", "CrPC 154"]

    # --- Case / Officer metadata (optional, forwarded from ChatRequest) ---
    fir_ref: Optional[str]          # FIR/Case reference number e.g. "FIR/2024/001"
    agency_name: Optional[str]      # Agency display name from profile

    # --- Retrieval ---
    retrieved_chunks: list[dict]    # list of RetrievedChunk.to_dict()
    max_rerank_score: float
    abstained: bool

    # --- Generation ---
    draft_response: str
    verified_citations: list[str]   # validated [DOC_ID:pXX] tags
    unverified_citations: list[str]

    # --- HITL ---
    hitl_required: bool
    hitl_status: Optional[str]      # None | "pending" | "approved" | "rejected"
    hitl_edited_text: Optional[str]

    # --- Export ---
    exported_path: Optional[str]

    # --- Conversation messages (LangGraph standard) ---
    messages: Annotated[list[Any], add_messages]

