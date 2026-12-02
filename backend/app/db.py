"""
NyayaCore – Shared DB Connection
==================================
Single SQLite connection per process, shared across modules.
"""
from __future__ import annotations

import sqlite3
from app.config import get_settings

_conn: sqlite3.Connection | None = None


def get_db_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        settings = get_settings()
        _conn = sqlite3.connect(str(settings.db_path), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA synchronous=NORMAL")
        _conn.execute("PRAGMA busy_timeout=5000")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn

