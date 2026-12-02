"""
NyayaCore – Compiled LangGraph StateGraph
==========================================
• Uses AsyncSqliteSaver (aiosqlite-backed) — initialized in FastAPI lifespan
• compile_workflow(checkpointer) is a pure factory, never called at import time
• All conditional edge functions are defined once only
"""
from __future__ import annotations

import logging
import os

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.graph.nodes import (
    abstain_node,
    citation_verifier,
    deterministic_router,
    export_node,
    hitl_review_gate,
    hybrid_retriever,
    single_pass_generator,
)
from app.graph.state import LawEnforcementState

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Conditional edge functions (defined ONCE)
# ---------------------------------------------------------------------------

def _retrieval_gate(state: LawEnforcementState) -> str:
    """ABSTAIN when no chunks found or rerank score below threshold."""
    settings = get_settings()
    score = float(state.get("max_rerank_score", 0.0))   # cast away numpy float32
    chunks = state.get("retrieved_chunks", [])
    if not chunks or score < settings.score_threshold:
        log.info("Gate: ABSTAIN score=%.4f chunks=%d", score, len(chunks))
        return "abstain"
    log.info("Gate: GENERATE score=%.4f chunks=%d", score, len(chunks))
    return "generate"


def _post_verification_route(state: LawEnforcementState) -> str:
    if (
        state.get("intent") == "legal_draft"
        and len(state.get("verified_citations") or []) > 0
        and "insufficient information" not in (state.get("draft_response") or "").lower()
    ):
        return "hitl"
    return "end"


def _hitl_outcome_route(state: LawEnforcementState) -> str:
    return "export" if state.get("hitl_status") == "approved" else "end"


# ---------------------------------------------------------------------------
# Graph factory – called once from lifespan with an already-open checkpointer
# ---------------------------------------------------------------------------

def compile_workflow(checkpointer: AsyncSqliteSaver):
    """
    Build and compile the NyayaCore StateGraph.
    Never instantiates a SqliteSaver or context manager itself.
    Call this inside the FastAPI lifespan after opening the checkpointer.
    """
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

    builder = StateGraph(LawEnforcementState)

    builder.add_node("router",    deterministic_router)
    builder.add_node("retriever", hybrid_retriever)
    builder.add_node("abstain",   abstain_node)
    builder.add_node("generator", single_pass_generator)
    builder.add_node("verifier",  citation_verifier)
    builder.add_node("hitl",      hitl_review_gate)
    builder.add_node("export",    export_node)

    builder.add_edge(START,       "router")
    builder.add_edge("router",    "retriever")
    builder.add_edge("abstain",   END)
    builder.add_edge("generator", "verifier")
    builder.add_edge("export",    END)

    builder.add_conditional_edges(
        "retriever", _retrieval_gate,
        {"abstain": "abstain", "generate": "generator"},
    )
    builder.add_conditional_edges(
        "verifier", _post_verification_route,
        {"hitl": "hitl", "end": END},
    )
    builder.add_conditional_edges(
        "hitl", _hitl_outcome_route,
        {"export": "export", "end": END},
    )

    graph = builder.compile(checkpointer=checkpointer)
    log.info("NyayaCore LangGraph compiled with AsyncSqliteSaver.")
    return graph
