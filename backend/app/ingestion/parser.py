"""
NyayaCore – Section-Aware Legal Document Parser
================================================
Extracts text from PDF files using PyMuPDF (fitz) and splits
into legally-meaningful chunks at Chapter / Section / Sub-section /
Explanation / Proviso boundaries.

Chunking rules
--------------
* Primary split on statutory structure markers (regex).
* Hard cap: 450 tokens (≈ 1800 chars). If a single section exceeds
  the cap it is split with 60-token (≈ 240 char) overlap.
* Metadata stored per chunk for RBAC pre-filtering.
* No arbitrary character-count splits on short sections.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Generator

import fitz  # PyMuPDF


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MAX_CHUNK_CHARS = 1_800   # ≈ 450 tokens (4 chars/token heuristic)
OVERLAP_CHARS = 240       # ≈ 60 tokens overlap when splitting oversized sections

# Regex patterns that mark the start of a new legal division
_SECTION_BOUNDARY = re.compile(
    r"""
    (?:^|\n)                                       # start of line
    (?:
        Chapter\s+[IVXLCDM]+                       # Chapter I, II, …
      | Section\s+\d+[A-Z]?(?:\s*[\.\-]\s*\d+)?   # Section 303, 303A, 303(2)
      | Sub-?[Ss]ection\s*\(\d+\)                  # Sub-section (1)
      | \d+[A-Z]?\.\s+[A-Z]                        # numbered clause: 1. Whoever…
      | Explanation\s*[\.\:\-]                      # Explanation.
      | Proviso\s*[\.\:\-]                          # Proviso.
      | CHAPTER\s+[IVXLCDM]+
      | PART\s+[IVXLCDM]+
      | Schedule\s+[IVXLCDM]+
    )
    """,
    re.VERBOSE | re.MULTILINE,
)

# Extract section number from text for metadata
_SECTION_NUM_RE = re.compile(
    r"Section\s+(\d+[A-Z]?(?:\s*/\s*\d+[A-Z]?)?)", re.IGNORECASE
)
_CHAPTER_NUM_RE = re.compile(r"Chapter\s+([IVXLCDM]+)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass
class DocumentChunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    section_num: str        # e.g. "303", "35(3)", "Chapter IV"
    page_num: int           # 1-based page where chunk starts
    clearance_tier: str     # tier_1_beat | tier_2_io | tier_3_command
    text: str
    char_count: int = field(init=False)

    def __post_init__(self) -> None:
        self.char_count = len(self.text)

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "section_num": self.section_num,
            "page_num": self.page_num,
            "clearance_tier": self.clearance_tier,
            "text": self.text,
        }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _make_chunk_id(doc_id: str, index: int) -> str:
    raw = f"{doc_id}::{index}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _extract_section_num(text: str) -> str:
    m = _SECTION_NUM_RE.search(text[:200])
    if m:
        return m.group(1).strip()
    m = _CHAPTER_NUM_RE.search(text[:200])
    if m:
        return f"Ch.{m.group(1)}"
    # Fallback: first non-empty line, truncated
    first_line = text.strip().split("\n")[0][:60].strip()
    return first_line if first_line else "—"


def _split_oversized(text: str) -> list[str]:
    """Split a single oversized block with overlap."""
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = start + MAX_CHUNK_CHARS
        chunk = text[start:end]
        # Try to break at a sentence boundary to avoid mid-sentence cuts
        if end < len(text):
            last_period = chunk.rfind(". ")
            if last_period > MAX_CHUNK_CHARS // 2:
                end = start + last_period + 1
                chunk = text[start:end]
        parts.append(chunk.strip())
        start = end - OVERLAP_CHARS
    return [p for p in parts if p]


# ---------------------------------------------------------------------------
# Page-level text extraction
# ---------------------------------------------------------------------------
def _extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Return list of (page_num_1based, page_text) pairs."""
    pages: list[tuple[int, str]] = []
    with fitz.open(str(pdf_path)) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text")  # type: ignore[attr-defined]
            if text.strip():
                pages.append((i, text))
    return pages


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def parse_pdf(
    pdf_path: Path,
    doc_id: str,
    doc_title: str,
    clearance_tier: str,
) -> list[DocumentChunk]:
    """
    Parse a legal PDF into structured DocumentChunk objects.

    Parameters
    ----------
    pdf_path:       Absolute path to the source PDF.
    doc_id:         Unique identifier for this document (e.g. "BNS_2023").
    doc_title:      Human-readable title stored in chunk metadata.
    clearance_tier: One of tier_1_beat | tier_2_io | tier_3_command.

    Returns
    -------
    List of DocumentChunk objects ready for indexing.
    """
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    pages = _extract_pages(pdf_path)
    if not pages:
        return []

    # --- Build a combined corpus with page markers ---
    # We track which character offset corresponds to which page
    full_text = ""
    page_offsets: list[tuple[int, int]] = []   # (char_start, page_num)

    for page_num, text in pages:
        start_offset = len(full_text)
        full_text += text + "\n"
        page_offsets.append((start_offset, page_num))

    # --- Find section boundaries ---
    boundaries: list[int] = [0]
    for m in _SECTION_BOUNDARY.finditer(full_text):
        if m.start() > 0:
            boundaries.append(m.start())
    boundaries.append(len(full_text))

    # --- Extract raw segments between boundaries ---
    raw_segments: list[tuple[int, str]] = []  # (char_offset, text)
    for i in range(len(boundaries) - 1):
        seg = full_text[boundaries[i] : boundaries[i + 1]].strip()
        if seg:
            raw_segments.append((boundaries[i], seg))

    # --- Convert segments to chunks (splitting oversized ones) ---
    chunks: list[DocumentChunk] = []
    idx = 0

    for char_offset, seg_text in raw_segments:
        # Determine page from offset
        page_num = 1
        for off, pg in page_offsets:
            if off <= char_offset:
                page_num = pg

        section_num = _extract_section_num(seg_text)

        sub_texts = (
            _split_oversized(seg_text)
            if len(seg_text) > MAX_CHUNK_CHARS
            else [seg_text]
        )

        for sub in sub_texts:
            if not sub.strip():
                continue
            chunks.append(
                DocumentChunk(
                    chunk_id=_make_chunk_id(doc_id, idx),
                    doc_id=doc_id,
                    doc_title=doc_title,
                    section_num=section_num,
                    page_num=page_num,
                    clearance_tier=clearance_tier,
                    text=sub,
                )
            )
            idx += 1

    return chunks


def iter_pdf_chunks(
    pdf_path: Path,
    doc_id: str,
    doc_title: str,
    clearance_tier: str,
) -> Generator[DocumentChunk, None, None]:
    """Streaming generator version of parse_pdf for large documents."""
    for chunk in parse_pdf(pdf_path, doc_id, doc_title, clearance_tier):
        yield chunk

