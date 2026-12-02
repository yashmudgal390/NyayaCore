"""
NyayaCore – Audit Routes
=========================
GET /audit/logs – Paginated immutable compliance ledger (Tier-3 only)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.auth.models import AuditLogPage, paginate_audit_logs
from app.auth.security import OfficerDep, require_tier_3
from app.db import get_db_conn

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get("/logs", response_model=AuditLogPage, dependencies=[Depends(require_tier_3)])
async def get_audit_logs(
    officer: OfficerDep,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    service_id_filter: str | None = Query(default=None),
):
    """
    Return paginated audit log entries.
    Accessible only to Tier-3 Command officers.
    Optional filter by service_id.
    """
    conn = get_db_conn()
    return paginate_audit_logs(
        conn,
        page=page,
        page_size=page_size,
        service_id_filter=service_id_filter,
    )

