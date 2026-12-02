"""
NyayaCore – Voice Dictation Routes
===================================
POST /voice/transcribe – Offline CPU Speech-to-Text via faster-whisper INT8
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.auth.security import OfficerDep
from app.llm.stt_runtime import transcribe_audio_bytes

log = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["Voice"])

_ALLOWED_MIME_TYPES = {
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/ogg",
    "audio/mp4",
    "audio/x-m4a",
}
_MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("/transcribe")
async def transcribe_voice(
    officer: OfficerDep,
    file: UploadFile = File(...),
):
    """
    Transcribe officer voice dictation (Hinglish/English) using faster-whisper
    INT8 on CPU without blocking the FastAPI event loop.
    """
    base_mime = (file.content_type or "").split(";")[0].strip().lower()
    if base_mime and base_mime not in _ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format '{base_mime}'. Allowed: webm, wav, ogg, mp4.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty.")
    if len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Audio file exceeds 10 MB limit.",
        )

    try:
        result = await asyncio.to_thread(
            transcribe_audio_bytes,
            audio_bytes,
            file.filename or "recording.webm",
        )
        log.info(
            "Voice transcribed: officer=%s lang=%s dur=%.2fs chars=%d",
            officer.service_id,
            result.get("language"),
            result.get("duration_sec", 0.0),
            len(result.get("transcript", "")),
        )
        return result
    except Exception as exc:
        log.exception("Voice transcription failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}") from exc
