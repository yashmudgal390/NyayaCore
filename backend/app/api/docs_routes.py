"""
NyayaCore – Document Management Routes
========================================
POST /docs/upload       – Ingest a PDF into the dual hybrid index (Tier-3 only)
GET  /docs/pdf/{doc_id} – Serve raw PDF bytes for the Citation Drawer viewer
GET  /docs/list         – List all indexed documents with metadata
DELETE /docs/{doc_id}   – Remove a document from the index (Tier-3 only)
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.auth.security import OfficerDep, require_tier_3
from app.config import RAW_PDFS_DIR
from app.db import get_db_conn
from app.ingestion.indexer import HybridIndexer

log = logging.getLogger(__name__)
router = APIRouter(prefix="/docs", tags=["Documents"])

_VALID_TIERS = {"tier_1_beat", "tier_2_io", "tier_3_command"}


# ---------------------------------------------------------------------------
# POST /docs/upload
# ---------------------------------------------------------------------------
@router.post("/upload", dependencies=[Depends(require_tier_3)])
async def upload_document(
    officer: OfficerDep,
    file: UploadFile = File(...),
    doc_id: str = Form(..., min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$"),
    doc_title: str = Form(..., min_length=2, max_length=200),
    clearance_tier: str = Form(...),
):
    """
    Upload and index a legal PDF document.
    Accessible to Tier-3 Command officers only.
    """
    if clearance_tier not in _VALID_TIERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"clearance_tier must be one of: {list(_VALID_TIERS)}",
        )

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only PDF files are accepted.",
        )

    # Check content type
    if file.content_type and "pdf" not in file.content_type.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="File content-type must be application/pdf.",
        )

    # Save PDF to raw_pdfs/
    RAW_PDFS_DIR.mkdir(parents=True, exist_ok=True)
    dest_path = RAW_PDFS_DIR / f"{doc_id}.pdf"

    contents = await file.read()
    if len(contents) > 100 * 1024 * 1024:  # 100 MB limit
        raise HTTPException(status_code=413, detail="File exceeds 100 MB limit.")

    with open(dest_path, "wb") as fh:
        fh.write(contents)

    # Index the document
    conn = get_db_conn()
    indexer = HybridIndexer(conn)
    try:
        count = indexer.index_pdf(dest_path, doc_id, doc_title, clearance_tier)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        log.exception("Indexing failed for doc_id=%s: %s", doc_id, exc)
        raise HTTPException(status_code=500, detail=f"Indexing failed: {exc}") from exc

    log.info(
        "Document uploaded: doc_id=%s chunks=%d tier=%s by %s",
        doc_id, count, clearance_tier, officer.service_id,
    )
    return {
        "doc_id": doc_id,
        "doc_title": doc_title,
        "clearance_tier": clearance_tier,
        "chunks_indexed": count,
        "pdf_path": str(dest_path),
    }


# ---------------------------------------------------------------------------
# GET /docs/list
# ---------------------------------------------------------------------------
@router.get("/list")
async def list_documents(officer: OfficerDep):
    """
    List all indexed documents the current officer is authorized to see.
    """
    conn = get_db_conn()
    rows = conn.execute(
        """
        SELECT doc_id, doc_title, clearance_tier,
               COUNT(*) as chunk_count,
               MIN(page_num) as min_page,
               MAX(page_num) as max_page
        FROM document_chunks
        WHERE clearance_tier IN ({})
        GROUP BY doc_id, doc_title, clearance_tier
        ORDER BY doc_title
        """.format(",".join("?" * len(officer.allowed_tiers))),
        officer.allowed_tiers,
    ).fetchall()

    return [
        {
            "doc_id": r["doc_id"],
            "doc_title": r["doc_title"],
            "clearance_tier": r["clearance_tier"],
            "chunk_count": r["chunk_count"],
            "page_range": [r["min_page"], r["max_page"]],
            "pdf_available": (RAW_PDFS_DIR / f"{r['doc_id']}.pdf").exists(),
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# GET /docs/chunk/{doc_id}/{page_num}
# ---------------------------------------------------------------------------
@router.get("/chunk/{doc_id}/{page_num}")
async def get_document_excerpt(doc_id: str, page_num: int, officer: OfficerDep):
    """Return statutory text excerpt for CitationDrawer preview (RBAC-enforced)."""
    conn = get_db_conn()
    rows = conn.execute(
        """
        SELECT doc_title, section_num, text
        FROM document_chunks
        WHERE doc_id = ? AND page_num = ? AND clearance_tier IN ({})
        ORDER BY chunk_id ASC
        LIMIT 3
        """.format(",".join("?" * len(officer.allowed_tiers))),
        [doc_id, page_num, *officer.allowed_tiers],
    ).fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail="Document excerpt not found or unauthorized.")

    excerpt = "\n\n".join(r["text"] for r in rows if r["text"])
    return {
        "doc_id": doc_id,
        "page_num": page_num,
        "doc_title": rows[0]["doc_title"],
        "section_num": rows[0]["section_num"],
        "excerpt": excerpt,
    }


# ---------------------------------------------------------------------------
# GET /docs/pdf/{doc_id}
# ---------------------------------------------------------------------------
@router.get("/pdf/{doc_id}")
async def serve_pdf(doc_id: str, officer: OfficerDep):
    """
    Serve the raw PDF for a document the officer is authorized to access.
    Used by the Citation Drawer embedded viewer.
    """
    # Verify the officer can access this document's tier
    conn = get_db_conn()
    row = conn.execute(
        "SELECT clearance_tier FROM document_chunks WHERE doc_id = ? LIMIT 1",
        (doc_id,),
    ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found in index.")

    if row["clearance_tier"] not in officer.allowed_tiers:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient clearance to access this document.",
        )

    pdf_path = RAW_PDFS_DIR / f"{doc_id}.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file not found on server.")

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"{doc_id}.pdf",
        content_disposition_type="inline",
    )


# ---------------------------------------------------------------------------
# DELETE /docs/{doc_id}
# ---------------------------------------------------------------------------
@router.delete("/{doc_id}", dependencies=[Depends(require_tier_3)])
async def delete_document(doc_id: str, officer: OfficerDep):
    """
    Remove all chunks for a document and delete its PDF. Tier-3 only.
    """
    conn = get_db_conn()
    indexer = HybridIndexer(conn)

    if not indexer.document_exists(doc_id):
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")

    deleted_chunks = indexer.delete_document(doc_id)

    # Remove PDF file
    pdf_path = RAW_PDFS_DIR / f"{doc_id}.pdf"
    pdf_path.unlink(missing_ok=True)

    log.info("Document deleted: doc_id=%s chunks=%d by %s", doc_id, deleted_chunks, officer.service_id)
    return {"doc_id": doc_id, "chunks_deleted": deleted_chunks}

