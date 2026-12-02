"""
NyayaCore – Authentication & Security Layer
============================================
Argon2id password hashing, JWT access tokens in HttpOnly cookies,
double-submit CSRF check, in-memory brute-force rate limiter, and
RBAC dependency guards for FastAPI routes.
"""
from __future__ import annotations

import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from jose import JWTError, jwt

from app.config import allowed_tiers_for, get_settings

# ---------------------------------------------------------------------------
# Argon2id hasher (configured from settings)
# ---------------------------------------------------------------------------
_settings = get_settings()

_hasher = PasswordHasher(
    time_cost=_settings.argon2_time_cost,
    memory_cost=_settings.argon2_memory_cost,
    parallelism=_settings.argon2_parallelism,
    hash_len=32,
    salt_len=16,
)


def hash_password(plaintext: str) -> str:
    """Return Argon2id hash of a plaintext password."""
    return _hasher.hash(plaintext)


def verify_password(plaintext: str, hashed: str) -> bool:
    """
    Verify plaintext against stored Argon2id hash.
    Returns True on match, False on mismatch or invalid hash.
    """
    try:
        return _hasher.verify(hashed, plaintext)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    """True if hash parameters are outdated and should be upgraded."""
    return _hasher.check_needs_rehash(hashed)


# ---------------------------------------------------------------------------
# JWT token creation & decoding
# ---------------------------------------------------------------------------
_JWT_SECRET = _settings.jwt_secret
_JWT_ALG = _settings.jwt_algorithm
_TOKEN_EXPIRE_MIN = _settings.access_token_expire_minutes


def create_access_token(
    service_id: str,
    clearance_tier: str,
    unit_id: str,
) -> tuple[str, str]:
    """
    Create a signed JWT access token and a matching CSRF token.

    Returns
    -------
    (jwt_token, csrf_token)
    """
    csrf_token = secrets.token_hex(32)
    expire = datetime.now(timezone.utc) + timedelta(minutes=_TOKEN_EXPIRE_MIN)
    payload = {
        "sub": service_id,
        "tier": clearance_tier,
        "unit": unit_id,
        "csrf": csrf_token,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    jwt_token = jwt.encode(payload, _JWT_SECRET, algorithm=_JWT_ALG)
    return jwt_token, csrf_token


def decode_access_token(token: str) -> dict:
    """
    Decode and validate a JWT token.
    Raises HTTPException 401 on failure.
    """
    try:
        return jwt.decode(token, _JWT_SECRET, algorithms=[_JWT_ALG])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# ---------------------------------------------------------------------------
# In-memory brute-force rate limiter
# ---------------------------------------------------------------------------
class LoginRateLimiter:
    """
    Tracks failed login attempts per service_id.
    Thread-safe for a single-process FastAPI server.
    """

    def __init__(self, max_attempts: int, lockout_seconds: int) -> None:
        self._max = max_attempts
        self._lockout = lockout_seconds
        # {service_id: (attempt_count, first_attempt_ts)}
        self._store: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))

    def is_locked(self, service_id: str) -> bool:
        count, first_ts = self._store[service_id]
        if count < self._max:
            return False
        if time.monotonic() - first_ts > self._lockout:
            # Window expired – reset
            self._store[service_id] = (0, 0.0)
            return False
        return True

    def record_failure(self, service_id: str) -> None:
        count, first_ts = self._store[service_id]
        if count == 0:
            first_ts = time.monotonic()
        elif time.monotonic() - first_ts > self._lockout:
            count = 0
            first_ts = time.monotonic()
        self._store[service_id] = (count + 1, first_ts)

    def reset(self, service_id: str) -> None:
        self._store[service_id] = (0, 0.0)


_rate_limiter = LoginRateLimiter(
    max_attempts=_settings.max_login_attempts,
    lockout_seconds=_settings.login_lockout_seconds,
)


def get_rate_limiter() -> LoginRateLimiter:
    return _rate_limiter


# ---------------------------------------------------------------------------
# FastAPI dependency: extract & validate current officer from cookie
# ---------------------------------------------------------------------------
class CurrentOfficer:
    """Parsed JWT claims for the authenticated officer."""

    def __init__(self, service_id: str, clearance_tier: str, unit_id: str) -> None:
        self.service_id = service_id
        self.clearance_tier = clearance_tier
        self.unit_id = unit_id
        self.allowed_tiers: list[str] = allowed_tiers_for(clearance_tier)


def _get_current_officer(
    request: Request,
    access_token: str | None = Cookie(default=None, alias="nyayacore_access"),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> CurrentOfficer:
    """
    FastAPI dependency: validates HttpOnly cookie JWT + CSRF header.
    Raises HTTP 401/403 on failure.
    """
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )

    payload = decode_access_token(access_token)

    # Double-submit CSRF check on state-changing methods
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        token_csrf = payload.get("csrf", "")
        if not x_csrf_token or not secrets.compare_digest(token_csrf, x_csrf_token):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token mismatch.",
            )

    return CurrentOfficer(
        service_id=payload["sub"],
        clearance_tier=payload["tier"],
        unit_id=payload["unit"],
    )


# Type alias for use in route signatures
OfficerDep = Annotated[CurrentOfficer, Depends(_get_current_officer)]


# ---------------------------------------------------------------------------
# RBAC tier guard factories
# ---------------------------------------------------------------------------
def require_tier(minimum_tier: str):
    """
    Returns a FastAPI dependency that enforces a minimum clearance tier.

    Usage::

        @router.get("/restricted")
        def view(officer: OfficerDep, _: None = Depends(require_tier("tier_2_io"))):
            ...
    """
    tier_order = {"tier_1_beat": 1, "tier_2_io": 2, "tier_3_command": 3}
    min_level = tier_order.get(minimum_tier, 1)

    def _guard(officer: OfficerDep) -> None:
        level = tier_order.get(officer.clearance_tier, 0)
        if level < min_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This resource requires clearance tier '{minimum_tier}' or above.",
            )

    return _guard


def require_tier_1(officer: OfficerDep) -> None:
    """Allow tier_1_beat and above."""


def require_tier_2(officer: OfficerDep) -> None:
    """Allow tier_2_io and above."""
    tier_order = {"tier_1_beat": 1, "tier_2_io": 2, "tier_3_command": 3}
    if tier_order.get(officer.clearance_tier, 0) < 2:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Investigating Officer (Tier-2) clearance required.",
        )


def require_tier_3(officer: OfficerDep) -> None:
    """Allow tier_3_command only."""
    if officer.clearance_tier != "tier_3_command":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Command / Legal Cell (Tier-3) clearance required.",
        )

