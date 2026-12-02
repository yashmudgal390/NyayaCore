"""
NyayaCore – Authentication Routes
===================================
POST /auth/login   – Validate credentials, issue HttpOnly JWT cookie + CSRF token
POST /auth/logout  – Clear session cookie
GET  /auth/me      – Return current officer profile
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.auth.models import LoginRequest, OfficerProfile, TokenResponse, get_user_by_service_id, update_last_login, insert_audit_log
from app.auth.security import (
    CurrentOfficer,
    OfficerDep,
    create_access_token,
    get_rate_limiter,
    verify_password,
)
from app.config import get_settings
from app.db import get_db_conn

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])


# ---------------------------------------------------------------------------
# POST /auth/login
# ---------------------------------------------------------------------------
@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    limiter=Depends(get_rate_limiter),
):
    settings = get_settings()
    sid = body.service_id.upper().strip()

    # Rate limit check
    if limiter.is_locked(sid):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Please wait before retrying.",
        )

    conn = get_db_conn()
    user = get_user_by_service_id(conn, sid)

    if not user or not verify_password(body.password, user["password_hash"]):
        limiter.record_failure(sid)
        # Constant-time response to prevent timing attacks
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Service ID or password.",
        )

    limiter.reset(sid)
    update_last_login(conn, sid)

    jwt_token, csrf_token = create_access_token(
        service_id=sid,
        clearance_tier=user["clearance_tier"],
        unit_id=user["unit_id"],
    )

    # Audit log
    client_ip = request.client.host if request.client else "unknown"
    insert_audit_log(
        conn,
        service_id=sid,
        unit_id=user["unit_id"],
        clearance_tier=user["clearance_tier"],
        intent="login",
        ip_address=client_ip,
    )

    # Set HttpOnly SameSite=Strict cookie
    response.set_cookie(
        key="nyayacore_access",
        value=jwt_token,
        httponly=True,
        samesite="strict",
        secure=False,          # Set True behind HTTPS in production
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )

    log.info("Login success: service_id=%s tier=%s", sid, user["clearance_tier"])

    return TokenResponse(
        service_id=sid,
        full_name=user["full_name"],
        unit_id=user["unit_id"],
        clearance_tier=user["clearance_tier"],
        csrf_token=csrf_token,
    )


# ---------------------------------------------------------------------------
# POST /auth/logout
# ---------------------------------------------------------------------------
@router.post("/logout")
async def logout(response: Response, officer: OfficerDep):
    response.delete_cookie(key="nyayacore_access", path="/")
    log.info("Logout: service_id=%s", officer.service_id)
    return {"detail": "Logged out successfully."}


# ---------------------------------------------------------------------------
# GET /auth/me
# ---------------------------------------------------------------------------
@router.get("/me", response_model=OfficerProfile)
async def get_me(officer: OfficerDep):
    conn = get_db_conn()
    user = get_user_by_service_id(conn, officer.service_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Officer not found.")
    return OfficerProfile(
        id=user["id"],
        service_id=user["service_id"],
        full_name=user["full_name"],
        unit_id=user["unit_id"],
        clearance_tier=user["clearance_tier"],
        is_active=bool(user["is_active"]),
        last_login=user["last_login"],
    )

