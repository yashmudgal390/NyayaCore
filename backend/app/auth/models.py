"""
NyayaCore – SQLite Schema & Pydantic Models (Auth & Audit)
===========================================================
Defines the `users`, `units`, and `audit_logs` tables and all
Pydantic request/response models used across the auth and audit
API routes.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from app.config import get_settings

# ---------------------------------------------------------------------------
# DDL – Users & Units
# ---------------------------------------------------------------------------
_DDL_USERS = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    service_id      TEXT NOT NULL UNIQUE,     -- badge/employee ID e.g. "HC-1042"
    full_name       TEXT NOT NULL,
    unit_id         TEXT NOT NULL,
    clearance_tier  TEXT NOT NULL,            -- tier_1_beat|tier_2_io|tier_3_command
    password_hash   TEXT NOT NULL,            -- Argon2id hash
    is_active       INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_login      TEXT
);
CREATE INDEX IF NOT EXISTS idx_users_service_id ON users (service_id);
"""

_DDL_UNITS = """
CREATE TABLE IF NOT EXISTS units (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id     TEXT NOT NULL UNIQUE,
    unit_name   TEXT NOT NULL,
    parent_unit TEXT
);
"""

# ---------------------------------------------------------------------------
# DDL – Immutable Audit Log (append-only; no UPDATE/DELETE triggers)
# ---------------------------------------------------------------------------
_DDL_AUDIT = """
CREATE TABLE IF NOT EXISTS audit_logs (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    service_id         TEXT NOT NULL,
    unit_id            TEXT NOT NULL,
    clearance_tier     TEXT NOT NULL,
    thread_id          TEXT,
    intent             TEXT,
    query_text         TEXT,
    retrieved_doc_ids  TEXT,     -- JSON array of doc_ids
    verified_citations TEXT,     -- JSON array of citation tags
    abstained          INTEGER NOT NULL DEFAULT 0,
    hitl_status        TEXT,     -- NULL | "pending" | "approved" | "rejected"
    exported_path      TEXT,
    ip_address         TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_service_id ON audit_logs (service_id);
CREATE INDEX IF NOT EXISTS idx_audit_timestamp  ON audit_logs (timestamp_utc);

-- Prevent UPDATE and DELETE on audit_logs (immutability enforcement)
CREATE TRIGGER IF NOT EXISTS audit_no_update
BEFORE UPDATE ON audit_logs BEGIN
    SELECT RAISE(ABORT, 'audit_logs rows are immutable');
END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete
BEFORE DELETE ON audit_logs BEGIN
    SELECT RAISE(ABORT, 'audit_logs rows cannot be deleted');
END;
"""


# ---------------------------------------------------------------------------
# Schema initialization
# ---------------------------------------------------------------------------
def init_auth_db(db_path: Path | sqlite3.Connection | None = None) -> sqlite3.Connection:
    """
    Initialize (or open) the auth/audit SQLite database.
    Returns the connection with WAL mode enabled.
    """
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
        conn.row_factory = sqlite3.Row
    else:
        settings = get_settings()
        path = db_path or settings.db_path
        path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(str(path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")

    with conn:
        conn.executescript(_DDL_USERS)
        conn.executescript(_DDL_UNITS)
        conn.executescript(_DDL_AUDIT)

    return conn


# ---------------------------------------------------------------------------
# Pydantic Models – Request / Response
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    service_id: str = Field(..., min_length=2, max_length=32, pattern=r"^[A-Za-z0-9\-]+$")
    password: str = Field(..., min_length=6, max_length=128)


class TokenResponse(BaseModel):
    service_id: str
    full_name: str
    unit_id: str
    clearance_tier: str
    csrf_token: str


class OfficerProfile(BaseModel):
    id: int
    service_id: str
    full_name: str
    unit_id: str
    clearance_tier: str
    is_active: bool
    last_login: Optional[str]


class AuditLogEntry(BaseModel):
    id: int
    timestamp_utc: str
    service_id: str
    unit_id: str
    clearance_tier: str
    thread_id: Optional[str]
    intent: Optional[str]
    query_text: Optional[str]
    retrieved_doc_ids: Optional[str]
    verified_citations: Optional[str]
    abstained: bool
    hitl_status: Optional[str]
    exported_path: Optional[str]
    ip_address: Optional[str]


class AuditLogPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AuditLogEntry]


# ---------------------------------------------------------------------------
# DB helper functions
# ---------------------------------------------------------------------------
def get_user_by_service_id(
    conn: sqlite3.Connection, service_id: str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM users WHERE service_id = ? AND is_active = 1",
        (service_id,),
    ).fetchone()


def update_last_login(conn: sqlite3.Connection, service_id: str) -> None:
    with conn:
        conn.execute(
            "UPDATE users SET last_login = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
            "WHERE service_id = ?",
            (service_id,),
        )


def insert_audit_log(conn: sqlite3.Connection, **kwargs) -> int:
    """
    Insert a row into audit_logs.
    Returns the new row id.
    Accepted kwargs: service_id, unit_id, clearance_tier, thread_id,
                     intent, query_text, retrieved_doc_ids,
                     verified_citations, abstained, hitl_status,
                     exported_path, ip_address.
    """
    cols = list(kwargs.keys())
    placeholders = ",".join("?" * len(cols))
    values = [kwargs[c] for c in cols]
    cur = conn.execute(
        f"INSERT INTO audit_logs ({','.join(cols)}) VALUES ({placeholders})",
        values,
    )
    conn.commit()
    return cur.lastrowid or 0


def paginate_audit_logs(
    conn: sqlite3.Connection,
    page: int = 1,
    page_size: int = 50,
    service_id_filter: str | None = None,
) -> AuditLogPage:
    base_where = ""
    params: list = []
    if service_id_filter:
        base_where = "WHERE service_id = ?"
        params.append(service_id_filter)

    total = conn.execute(
        f"SELECT COUNT(*) FROM audit_logs {base_where}", params
    ).fetchone()[0]

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"SELECT * FROM audit_logs {base_where} "
        f"ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [page_size, offset],
    ).fetchall()

    items = [
        AuditLogEntry(
            id=r["id"],
            timestamp_utc=r["timestamp_utc"],
            service_id=r["service_id"],
            unit_id=r["unit_id"],
            clearance_tier=r["clearance_tier"],
            thread_id=r["thread_id"],
            intent=r["intent"],
            query_text=r["query_text"],
            retrieved_doc_ids=r["retrieved_doc_ids"],
            verified_citations=r["verified_citations"],
            abstained=bool(r["abstained"]),
            hitl_status=r["hitl_status"],
            exported_path=r["exported_path"],
            ip_address=r["ip_address"],
        )
        for r in rows
    ]
    return AuditLogPage(total=total, page=page, page_size=page_size, items=items)

