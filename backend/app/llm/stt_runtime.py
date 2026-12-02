"""
NyayaCore – Offline CPU Speech-to-Text Runtime (faster-whisper INT8)
=====================================================================
Lazy singleton wrapper around faster_whisper.WhisperModel:
  • Loads "base" model on CPU with INT8 quantization (zero PyTorch/CUDA)
  • Uses CTranslate2 + PyAV for in-memory audio decoding (no system FFmpeg)
  • Serializes transcription calls safely with a threading.Lock
"""
from __future__ import annotations

import inspect
import io
import logging
from threading import Lock

import av

# PyAV >= 14 renamed `metadata_error` -> `metadata_errors`; patch av.open
# before faster-whisper calls it so both older and newer PyAV versions work.
_orig_av_open = av.open
try:
    _av_open_params = set(inspect.signature(_orig_av_open).parameters)
except (ValueError, TypeError):
    _av_open_params = set()


def _compat_av_open(*args, **kwargs):
    if "metadata_error" in kwargs:
        val = kwargs.pop("metadata_error")
        if "metadata_errors" in _av_open_params:
            kwargs.setdefault("metadata_errors", val)
    if "metadata_errors" in kwargs and "metadata_errors" not in _av_open_params:
        try:
            return _orig_av_open(*args, **kwargs)
        except TypeError:
            kwargs.pop("metadata_errors", None)
    return _orig_av_open(*args, **kwargs)


av.open = _compat_av_open

log = logging.getLogger(__name__)

LEGAL_HINGLISH_PROMPT = (
    "Indian police investigation query in Hinglish and English. "
    "Sections of BNS, BNSS, BSA, IPC, CrPC, IEA, FIR, SOP. "
    "Bike se mobile snatching hui hai, IPC 356 ki jagah ab kaunsa BNS section lagega aur kya punishment hai? "
    "Chori, dhokhadhadi, marpeet, giraftari, talashi, Section 303, 304, 318, 35(3), 94, 105, 173, 63."
)


class CPUSTTRuntime:
    """Thread-safe lazy singleton for faster-whisper CPU INT8 transcription."""

    _instance: "CPUSTTRuntime | None" = None
    _init_lock: Lock = Lock()

    def __new__(cls) -> "CPUSTTRuntime":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    obj = object.__new__(cls)
                    obj._model = None
                    obj._infer_lock = Lock()
                    cls._instance = obj
        return cls._instance

    def _load(self):
        if self._model is not None:
            return self._model
        with self._init_lock:
            if self._model is None:
                from faster_whisper import WhisperModel  # type: ignore

                log.info("Loading faster-whisper 'small' model (cpu, int8, cpu_threads=4)…")
                self._model = WhisperModel(
                    "small",
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=4,
                )
                log.info("faster-whisper 'small' model loaded successfully.")
        return self._model

    def transcribe_bytes(
        self,
        audio_bytes: bytes,
        filename: str = "recording.webm",
    ) -> dict:
        """Transcribe raw audio bytes from an in-memory BytesIO stream."""
        model = self._load()
        audio_stream = io.BytesIO(audio_bytes)
        audio_stream.name = filename or "recording.webm"

        with self._infer_lock:
            segments, info = model.transcribe(
                audio_stream,
                beam_size=5,
                best_of=5,
                temperature=0.0,
                condition_on_previous_text=False,
                initial_prompt=LEGAL_HINGLISH_PROMPT,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 350},
            )
            text = " ".join(
                seg.text.strip() for seg in segments if seg.text and seg.text.strip()
            ).strip()

        return {
            "transcript": text,
            "language": getattr(info, "language", "unknown") or "unknown",
            "duration_sec": round(float(getattr(info, "duration", 0.0) or 0.0), 2),
        }


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "recording.webm",
) -> dict:
    """Convenience function delegating to the CPUSTTRuntime singleton."""
    return CPUSTTRuntime().transcribe_bytes(audio_bytes, filename=filename)
