"""
NyayaCore – Dual Hybrid Indexer
================================
Encodes document chunks with ONNX FastEmbed (BGE-small-en, 384-dim)
and writes both dense float32 blobs and BM25 FTS5 entries to SQLite.

Schema
------
  document_chunks      – primary table with vector column
  document_chunks_fts  – FTS5 virtual table mirroring text for BM25

Both tables carry clearance_tier so the retrieval layer can apply
RBAC pre-filtering BEFORE any similarity computation.
"""
from __future__ import annotations

import logging
import sqlite3
import struct
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from fastembed import TextEmbedding

from app.config import get_settings
from app.ingestion.parser import DocumentChunk

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema DDL
# ---------------------------------------------------------------------------
_DDL_CHUNKS = """
CREATE TABLE IF NOT EXISTS document_chunks (
    chunk_id       TEXT PRIMARY KEY,
    doc_id         TEXT NOT NULL,
    doc_title      TEXT NOT NULL,
    section_num    TEXT NOT NULL,
    page_num       INTEGER NOT NULL,
    clearance_tier TEXT NOT NULL,
    text           TEXT NOT NULL,
    embedding      BLOB NOT NULL    -- float32 array, 384-dim, L2-normalized
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_id
    ON document_chunks (doc_id);
CREATE INDEX IF NOT EXISTS idx_chunks_tier
    ON document_chunks (clearance_tier);
"""

_DDL_FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts
USING fts5(
    chunk_id UNINDEXED,
    doc_id   UNINDEXED,
    section_num,
    clearance_tier UNINDEXED,
    text,
    content='document_chunks',
    content_rowid='rowid',
    tokenize='porter unicode61'
);
"""

_DDL_TRIGGERS = """
-- Keep FTS in sync with the primary table
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON document_chunks BEGIN
    INSERT INTO document_chunks_fts(rowid, chunk_id, doc_id, section_num, clearance_tier, text)
    VALUES (new.rowid, new.chunk_id, new.doc_id, new.section_num, new.clearance_tier, new.text);
END;

CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON document_chunks BEGIN
    INSERT INTO document_chunks_fts(document_chunks_fts, rowid, chunk_id, doc_id, section_num, clearance_tier, text)
    VALUES ('delete', old.rowid, old.chunk_id, old.doc_id, old.section_num, old.clearance_tier, old.text);
END;

CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON document_chunks BEGIN
    INSERT INTO document_chunks_fts(document_chunks_fts, rowid, chunk_id, doc_id, section_num, clearance_tier, text)
    VALUES ('delete', old.rowid, old.chunk_id, old.doc_id, old.section_num, old.clearance_tier, old.text);
    INSERT INTO document_chunks_fts(rowid, chunk_id, doc_id, section_num, clearance_tier, text)
    VALUES (new.rowid, new.chunk_id, new.doc_id, new.section_num, new.clearance_tier, new.text);
END;
"""


# ---------------------------------------------------------------------------
# Embedding helper (singleton per process)
# ---------------------------------------------------------------------------
_embedder: TextEmbedding | None = None


def _get_embedder() -> TextEmbedding:
    global _embedder
    if _embedder is None:
        settings = get_settings()
        log.info("Loading ONNX embedder: %s", settings.embedder_model)
        _embedder = TextEmbedding(
            model_name=settings.embedder_model,
            # Force CPU ONNX – no CUDA
            providers=["CPUExecutionProvider"],
        )
    return _embedder


# ---------------------------------------------------------------------------
# Vector serialization helpers
# ---------------------------------------------------------------------------
def _vec_to_blob(vec: np.ndarray) -> bytes:
    """Serialize normalized float32 numpy array to raw bytes."""
    arr = vec.astype(np.float32)
    norm = np.linalg.norm(arr)
    if norm > 0:
        arr = arr / norm
    return arr.tobytes()


def _blob_to_vec(blob: bytes) -> np.ndarray:
    """Deserialize raw bytes back to float32 numpy array."""
    return np.frombuffer(blob, dtype=np.float32).copy()


# ---------------------------------------------------------------------------
# Database initialization
# ---------------------------------------------------------------------------
def init_db(db_path: Path | None = None) -> sqlite3.Connection:
    """
    Open (or create) the main SQLite DB, run schema migrations,
    and return the connection. Caller must close when done.
    """
    settings = get_settings()
    path = db_path or settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")

    with conn:
        conn.executescript(_DDL_CHUNKS)
        conn.executescript(_DDL_FTS)
        conn.executescript(_DDL_TRIGGERS)

    log.info("SQLite DB initialized at %s", path)
    return conn


# ---------------------------------------------------------------------------
# Indexer
# ---------------------------------------------------------------------------
class HybridIndexer:
    """
    Encodes and stores DocumentChunk objects into the dual SQLite index
    (dense vector table + FTS5 BM25 virtual table).
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._embedder = _get_embedder()

    def index_chunks(
        self,
        chunks: Iterable[DocumentChunk],
        batch_size: int = 32,
        skip_existing: bool = True,
    ) -> int:
        """
        Encode and store chunks. Returns count of newly inserted chunks.
        Skips chunks whose chunk_id already exists when skip_existing=True.
        """
        chunk_list = list(chunks)
        if not chunk_list:
            log.warning("No chunks provided to index.")
            return 0

        # Filter already-indexed if requested
        if skip_existing:
            existing_ids = {
                row[0]
                for row in self._conn.execute(
                    "SELECT chunk_id FROM document_chunks"
                )
            }
            chunk_list = [c for c in chunk_list if c.chunk_id not in existing_ids]

        if not chunk_list:
            log.info("All chunks already indexed.")
            return 0

        inserted = 0
        for i in range(0, len(chunk_list), batch_size):
            batch = chunk_list[i : i + batch_size]
            texts = [c.text for c in batch]

            # Encode batch via ONNX
            embeddings: list[np.ndarray] = list(self._embedder.embed(texts))

            rows = []
            for chunk, emb in zip(batch, embeddings):
                rows.append((
                    chunk.chunk_id,
                    chunk.doc_id,
                    chunk.doc_title,
                    chunk.section_num,
                    chunk.page_num,
                    chunk.clearance_tier,
                    chunk.text,
                    _vec_to_blob(emb),
                ))

            with self._conn:
                self._conn.executemany(
                    """
                    INSERT OR IGNORE INTO document_chunks
                        (chunk_id, doc_id, doc_title, section_num, page_num,
                         clearance_tier, text, embedding)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            inserted += len(rows)
            log.info("Indexed batch %d/%d (%d chunks)", i // batch_size + 1,
                     (len(chunk_list) + batch_size - 1) // batch_size, len(rows))

        return inserted

    def index_pdf(
        self,
        pdf_path: Path,
        doc_id: str,
        doc_title: str,
        clearance_tier: str,
        batch_size: int = 32,
    ) -> int:
        """Convenience wrapper: parse PDF and index all chunks."""
        from app.ingestion.parser import parse_pdf

        log.info("Parsing PDF: %s (doc_id=%s, tier=%s)", pdf_path.name, doc_id, clearance_tier)
        chunks = parse_pdf(pdf_path, doc_id, doc_title, clearance_tier)
        log.info("Parsed %d chunks from %s", len(chunks), pdf_path.name)
        return self.index_chunks(chunks, batch_size=batch_size)

    def delete_document(self, doc_id: str) -> int:
        """Remove all chunks for a given doc_id from both tables."""
        cur = self._conn.execute(
            "DELETE FROM document_chunks WHERE doc_id = ?", (doc_id,)
        )
        self._conn.commit()
        log.info("Deleted %d chunks for doc_id=%s", cur.rowcount, doc_id)
        return cur.rowcount

    def document_exists(self, doc_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM document_chunks WHERE doc_id = ? LIMIT 1", (doc_id,)
        ).fetchone()
        return row is not None


# ---------------------------------------------------------------------------
# Standalone convenience function
# ---------------------------------------------------------------------------
def build_index(
    pdf_path: Path,
    doc_id: str,
    doc_title: str,
    clearance_tier: str,
    db_path: Path | None = None,
) -> int:
    """
    One-shot helper: open DB, index a PDF, close DB.
    Returns number of chunks indexed.
    """
    conn = init_db(db_path)
    try:
        indexer = HybridIndexer(conn)
        return indexer.index_pdf(pdf_path, doc_id, doc_title, clearance_tier)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Vector retrieval helpers (used by hybrid_engine)
# ---------------------------------------------------------------------------
def embed_query(query: str) -> np.ndarray:
    """Encode a single query string and return normalized float32 vector."""
    embedder = _get_embedder()
    vecs = list(embedder.embed([query]))
    vec = vecs[0].astype(np.float32)
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Return cosine similarity between two pre-normalized vectors."""
    return float(np.dot(a, b))


def fetch_all_embeddings(
    conn: sqlite3.Connection,
    allowed_tiers: list[str],
) -> list[tuple[str, np.ndarray]]:
    """
    Fetch (chunk_id, embedding) for all chunks accessible to the given tiers.
    Pre-filters by clearance_tier BEFORE loading embeddings into Python.
    """
    placeholders = ",".join("?" * len(allowed_tiers))
    rows = conn.execute(
        f"SELECT chunk_id, embedding FROM document_chunks "
        f"WHERE clearance_tier IN ({placeholders})",
        allowed_tiers,
    ).fetchall()
    return [(row[0], _blob_to_vec(row[1])) for row in rows]

