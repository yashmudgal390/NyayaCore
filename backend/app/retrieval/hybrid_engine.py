"""
NyayaCore – Pre-Filtered Hybrid Retrieval Engine
=================================================
Implements the full retrieval pipeline:

  1. RBAC pre-filter: WHERE clearance_tier IN (...) BEFORE any scoring
  2. FTS5 BM25 lexical search (exact statutory number matching)
  3. ONNX BGE-small dense cosine similarity search
  4. Reciprocal Rank Fusion (RRF, k=60) to merge ranked lists
  5. CPU FlashRank reranker (ms-marco-TinyBERT-L-2-v2)

Restricted chunks NEVER enter Python memory for unauthorized officers.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

from app.config import get_settings
from app.ingestion.indexer import _blob_to_vec, embed_query

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------
@dataclass
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    section_num: str
    page_num: int
    clearance_tier: str
    text: str
    bm25_rank: Optional[int] = None
    dense_rank: Optional[int] = None
    rrf_score: float = 0.0
    rerank_score: float = 0.0

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "section_num": self.section_num,
            "page_num": self.page_num,
            "clearance_tier": self.clearance_tier,
            "text": self.text,
            "rerank_score": float(round(float(self.rerank_score), 4)),
        }


# ---------------------------------------------------------------------------
# FTS5 query sanitizer — strips punctuation and joins keywords with OR
# so natural-language / Hinglish queries match statutory keywords via BM25.
# ---------------------------------------------------------------------------
_FTS5_NON_ALNUM = re.compile(r"[^\w\s]+", re.UNICODE)

def _sanitize_fts5(query: str) -> str:
    """Strip FTS5 syntax chars, deduplicate tokens, and join with OR for BM25 matching."""
    cleaned = _FTS5_NON_ALNUM.sub(" ", query)
    tokens = list(dict.fromkeys(t for t in cleaned.split() if len(t) >= 2))
    if not tokens:
        return ""
    return " OR ".join(tokens)


# ---------------------------------------------------------------------------
# BM25 FTS5 search
# ---------------------------------------------------------------------------
def _bm25_search(
    conn: sqlite3.Connection,
    query: str,
    allowed_tiers: list[str],
    top_k: int = 20,
) -> list[tuple[str, int]]:
    """
    Returns list of (chunk_id, rank_position) ordered by BM25 score.
    Pre-filtered by clearance_tier BEFORE scoring.
    Special FTS5 characters are stripped so queries like "Section 35(3)"
    never trigger 'fts5: syntax error'.
    """
    fts_query = _sanitize_fts5(query)
    if not fts_query:
        return []

    tiers_ph = ",".join("?" * len(allowed_tiers))

    try:
        rows = conn.execute(
            f"""
            SELECT f.chunk_id
            FROM document_chunks_fts f
            JOIN document_chunks c ON f.chunk_id = c.chunk_id
            WHERE document_chunks_fts MATCH ?
              AND c.clearance_tier IN ({tiers_ph})
            ORDER BY bm25(document_chunks_fts)
            LIMIT ?
            """,
            [fts_query, *allowed_tiers, top_k],
        ).fetchall()
    except Exception as exc:
        log.warning("FTS5 search failed (query=%r): %s", fts_query, exc)
        return []

    return [(row[0], rank + 1) for rank, row in enumerate(rows)]


# ---------------------------------------------------------------------------
# Dense cosine similarity search
# ---------------------------------------------------------------------------
def _dense_search(
    conn: sqlite3.Connection,
    query_vec: np.ndarray,
    allowed_tiers: list[str],
    top_k: int = 20,
) -> list[tuple[str, int]]:
    """
    Brute-force cosine similarity against all RBAC-allowed embeddings.
    Returns list of (chunk_id, rank_position).
    """
    tiers_ph = ",".join("?" * len(allowed_tiers))
    rows = conn.execute(
        f"SELECT chunk_id, embedding FROM document_chunks "
        f"WHERE clearance_tier IN ({tiers_ph})",
        allowed_tiers,
    ).fetchall()

    if not rows:
        return []

    chunk_ids = [r[0] for r in rows]
    matrix = np.stack([_blob_to_vec(r[1]) for r in rows])  # (N, 384)

    scores = matrix @ query_vec  # cosine sim (vectors are pre-normalized)

    # Get top-k indices
    k = min(top_k, len(scores))
    top_indices = np.argpartition(scores, -k)[-k:]
    top_indices = top_indices[np.argsort(scores[top_indices])[::-1]]

    return [(chunk_ids[i], rank + 1) for rank, i in enumerate(top_indices)]


# ---------------------------------------------------------------------------
# Reciprocal Rank Fusion
# ---------------------------------------------------------------------------
def _rrf_merge(
    bm25_ranked: list[tuple[str, int]],
    dense_ranked: list[tuple[str, int]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """
    Merge two ranked lists via RRF.
    Returns list of (chunk_id, rrf_score) sorted descending.
    """
    scores: dict[str, float] = {}

    for chunk_id, rank in bm25_ranked:
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)

    for chunk_id, rank in dense_ranked:
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)

    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


# ---------------------------------------------------------------------------
# FlashRank reranker
# ---------------------------------------------------------------------------
_reranker = None


def _get_reranker():
    global _reranker
    if _reranker is None:
        try:
            from flashrank import Ranker  # type: ignore
            settings = get_settings()
            cache_path = str(Path(tempfile.gettempdir()) / "flashrank")
            _reranker = Ranker(model_name=settings.reranker_model, cache_dir=cache_path)
            log.info("FlashRank reranker loaded: %s", settings.reranker_model)
        except ImportError:
            log.warning("flashrank not installed; skipping reranking step.")
            _reranker = None
    return _reranker


def _rerank(
    query: str,
    chunks: list[RetrievedChunk],
    top_n: int = 10,
) -> list[RetrievedChunk]:
    """
    Rerank chunks using FlashRank. Returns top_n chunks sorted by score.
    Falls back to RRF ordering if FlashRank is unavailable.
    """
    ranker = _get_reranker()
    if ranker is None or not chunks:
        return chunks[:top_n]

    try:
        from flashrank import RerankRequest  # type: ignore
        passages = [{"id": c.chunk_id, "text": c.text} for c in chunks]
        req = RerankRequest(query=query, passages=passages)
        results = ranker.rerank(req)

        # Map scores back to chunks (explicit Python float for msgpack safety)
        score_map = {r["id"]: float(r["score"]) for r in results}
        for c in chunks:
            c.rerank_score = float(score_map.get(c.chunk_id, 0.0))

        return sorted(chunks, key=lambda x: x.rerank_score, reverse=True)[:top_n]
    except Exception as exc:
        log.warning("Reranking failed: %s — using RRF order.", exc)
        return chunks[:top_n]


# ---------------------------------------------------------------------------
# Public hybrid retrieval function
# ---------------------------------------------------------------------------
def hybrid_retrieve(
    conn: sqlite3.Connection,
    query: str,
    allowed_tiers: list[str],
    top_k_bm25: int | None = None,
    top_k_dense: int | None = None,
    rerank_top_n: int | None = None,
    rerank_final_n: int | None = None,
    extracted_sections: list[str] | None = None,
) -> list[RetrievedChunk]:
    """
    Full hybrid retrieval pipeline with RBAC pre-filtering.

    Parameters
    ----------
    conn:           Shared SQLite connection.
    query:          User query string.
    allowed_tiers:  List of clearance_tier values the officer may access.
    top_k_bm25:     BM25 candidate count (default from settings).
    top_k_dense:    Dense candidate count (default from settings).
    rerank_top_n:   Input to reranker (default from settings).
    rerank_final_n: Final returned chunk count (default from settings).

    Returns
    -------
    List of RetrievedChunk objects, up to rerank_final_n, ordered by
    rerank_score descending.
    """
    settings = get_settings()
    top_k_bm25 = top_k_bm25 or settings.top_k_bm25
    top_k_dense = top_k_dense or settings.top_k_dense
    rerank_top_n = rerank_top_n or settings.rerank_top_n
    rerank_final_n = rerank_final_n or settings.rerank_final_n

    # 1. BM25 lexical search (pre-filtered)
    bm25_ranked = _bm25_search(conn, query, allowed_tiers, top_k=top_k_bm25)

    # 2. Dense search (pre-filtered)
    query_vec = embed_query(query)
    dense_ranked = _dense_search(conn, query_vec, allowed_tiers, top_k=top_k_dense)

    # 3. RRF merge (top-20 combined candidates)
    merged = _rrf_merge(bm25_ranked, dense_ranked, k=settings.rrf_k)[:20]
    if not merged:
        return []

    # 4. Fetch full chunk data for merged candidates
    candidate_ids = [cid for cid, _ in merged]
    rrf_score_map = {cid: score for cid, score in merged}

    placeholders = ",".join("?" * len(candidate_ids))
    rows = conn.execute(
        f"SELECT chunk_id, doc_id, doc_title, section_num, page_num, clearance_tier, text "
        f"FROM document_chunks WHERE chunk_id IN ({placeholders})",
        candidate_ids,
    ).fetchall()

    chunks: list[RetrievedChunk] = []
    for row in rows:
        chunks.append(
            RetrievedChunk(
                chunk_id=row[0],
                doc_id=row[1],
                doc_title=row[2],
                section_num=row[3],
                page_num=row[4],
                clearance_tier=row[5],
                text=row[6],
                rrf_score=rrf_score_map.get(row[0], 0.0),
            )
        )

    # Sort by RRF score before reranking
    chunks.sort(key=lambda x: x.rrf_score, reverse=True)

    # 5. Rerank top-N candidates down to final_n
    rerank_input = chunks[:rerank_top_n]
    final_chunks = _rerank(query, rerank_input, top_n=rerank_final_n)

    # 6. Multi-section boost: ensure at least the top matching chunk for each
    #    extracted section is represented within rerank_final_n (default 4).
    if extracted_sections and len(extracted_sections) > 1:
        selected: list[RetrievedChunk] = []
        seen_ids: set[str] = set()

        for sec in extracted_sections:
            sec_clean = sec.replace("_", " ").strip()
            sec_bm25 = _bm25_search(conn, sec_clean, allowed_tiers, top_k=5)
            sec_vec = embed_query(sec_clean)
            sec_dense = _dense_search(conn, sec_vec, allowed_tiers, top_k=5)
            sec_merged = _rrf_merge(sec_bm25, sec_dense, k=settings.rrf_k)
            if not sec_merged:
                continue
            top_cid = sec_merged[0][0]
            if top_cid in seen_ids:
                continue
            match_chunk = next((c for c in chunks if c.chunk_id == top_cid), None)
            if match_chunk is None:
                row = conn.execute(
                    "SELECT chunk_id, doc_id, doc_title, section_num, page_num, clearance_tier, text "
                    "FROM document_chunks WHERE chunk_id = ?",
                    (top_cid,),
                ).fetchone()
                if row:
                    match_chunk = RetrievedChunk(
                        chunk_id=row[0],
                        doc_id=row[1],
                        doc_title=row[2],
                        section_num=row[3],
                        page_num=row[4],
                        clearance_tier=row[5],
                        text=row[6],
                        rerank_score=float(final_chunks[0].rerank_score) if final_chunks else 0.5,
                    )
            if match_chunk is not None:
                selected.append(match_chunk)
                seen_ids.add(match_chunk.chunk_id)
                if len(selected) >= rerank_final_n:
                    break

        for c in final_chunks:
            if len(selected) >= rerank_final_n:
                break
            if c.chunk_id not in seen_ids:
                selected.append(c)
                seen_ids.add(c.chunk_id)

        if selected:
            final_chunks = selected[:rerank_final_n]

    log.info(
        "hybrid_retrieve: bm25=%d dense=%d merged=%d reranked=%d",
        len(bm25_ranked),
        len(dense_ranked),
        len(merged),
        len(final_chunks),
    )
    return final_chunks

