"""
NyayaCore – Deterministic PII Redaction Utility
================================================
Fast, zero-LLM regex & heuristic scrubber for anonymizing case transcripts
before academy training or legal review export.
"""
from __future__ import annotations

import re

_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")
_BANK_ACCT_RE = re.compile(
    r"(?i)\b(?:account|acct|a/c)\s*(?:no\.?|number|#|:)?\s*[:\-]?\s*(\d{9,18})\b"
)
_IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_ADDRESS_RE = re.compile(
    r"(?im)^((?:Address|R/o|Resident\s+of)\s*[:\-]\s*)(.+)$"
)


def redact_pii(
    text: str,
    extra_names: list[str] | None = None,
) -> tuple[str, dict[str, int]]:
    """
    Mask sensitive PII tokens in `text` and return `(sanitized_text, redaction_counts)`.
    """
    counts: dict[str, int] = {
        "aadhaar": 0,
        "pan": 0,
        "phone": 0,
        "bank_account": 0,
        "ifsc": 0,
        "email": 0,
        "person": 0,
        "address": 0,
    }
    if not text:
        return text, counts

    sanitized = text

    # 1. Explicit named persons first (before other replacements alter context)
    if extra_names:
        for raw_name in extra_names:
            name = (raw_name or "").strip()
            if len(name) < 2:
                continue
            name_re = re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE)
            sanitized, n = name_re.subn("[PERSON_REDACTED]", sanitized)
            counts["person"] += n

    # 2. Address lines (Address: ... / R/o ...)
    sanitized, n = _ADDRESS_RE.subn(r"\1[ADDRESS_REDACTED]", sanitized)
    counts["address"] += n

    # 3. Email addresses
    sanitized, n = _EMAIL_RE.subn("[EMAIL_REDACTED]", sanitized)
    counts["email"] += n

    # 4. IFSC codes
    sanitized, n = _IFSC_RE.subn("[IFSC_REDACTED]", sanitized)
    counts["ifsc"] += n

    # 5. PAN cards
    sanitized, n = _PAN_RE.subn("[PAN_REDACTED]", sanitized)
    counts["pan"] += n

    # 6. Bank account numbers (9-18 digits following account / a/c keywords)
    def _acct_sub(m: re.Match[str]) -> str:
        full = m.group(0)
        acct_digits = m.group(1)
        return full.replace(acct_digits, "[BANK_ACCT_REDACTED]")

    sanitized, n = _BANK_ACCT_RE.subn(_acct_sub, sanitized)
    counts["bank_account"] += n

    # 7. Aadhaar numbers (12 digits, optional spaces/hyphens)
    sanitized, n = _AADHAAR_RE.subn("[AADHAAR_REDACTED]", sanitized)
    counts["aadhaar"] += n

    # 8. Indian mobile numbers (10 digits starting 6-9, optional +91)
    sanitized, n = _PHONE_RE.subn("[PHONE_REDACTED]", sanitized)
    counts["phone"] += n

    return sanitized, counts
