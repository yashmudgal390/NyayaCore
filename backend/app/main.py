"""
NyayaCore – FastAPI Application Entry Point
============================================
Mounts all routers, configures security headers, CORS, rate limiting,
and initializes DB + AsyncSqliteSaver graph inside the async lifespan.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from app.auth.models import init_auth_db
from app.config import get_agency_profile, get_settings
from app.graph.workflow import compile_workflow
from app.ingestion.indexer import init_db

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ]
)
log = logging.getLogger("nyayacore")
logging.basicConfig(level=logging.INFO)

settings = get_settings()
limiter = Limiter(key_func=get_remote_address)


# ---------------------------------------------------------------------------
# Lifespan – AsyncSqliteSaver opened here, graph stored on app.state
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Init SQLite DB schemas
    log.info("NyayaCore starting up…")
    conn = init_db()
    init_auth_db(conn)
    conn.close()

    # 2. Open async checkpointer + compile graph
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    ckpt_path = str(settings.checkpoints_db_path)
    async with AsyncSqliteSaver.from_conn_string(ckpt_path) as checkpointer:
        await checkpointer.setup()
        app.state.graph = compile_workflow(checkpointer)

        profile = get_agency_profile()
        log.info(
            "Agency profile loaded: %s | %s",
            profile.get("agency_name", "—"),
            profile.get("unit_code", "—"),
        )

        yield   # <-- server runs here

    log.info("NyayaCore shutting down.")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="NyayaCore",
    description=(
        "Air-gapped CPU-only Legal RAG platform for law enforcement. "
        "Supports BNS/BNSS/BSA statute lookup, SOP checklists, "
        "and HITL legal notice drafting."
    ),
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS — explicit origin + credentials (never "*" with credentials)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,   # ["http://localhost:3000"]
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
)


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    is_pdf_route = request.url.path.startswith("/api/docs/pdf/")
    if not is_pdf_route:
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "frame-src 'self' blob:; "
        )
    else:
        # Allow the Next.js CitationDrawer (localhost:3000) to embed PDFs in an iframe
        origins = " ".join(settings.allowed_origins)
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; object-src 'self' blob:; frame-ancestors 'self' {origins};"
        )
    return response


# ---------------------------------------------------------------------------
# Mount routers
# ---------------------------------------------------------------------------
from app.api.auth_routes import router as auth_router
from app.api.chat_routes import router as chat_router
from app.api.docs_routes import router as docs_router
from app.api.audit_routes import router as audit_router
from app.api.voice_routes import router as voice_router

app.include_router(auth_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(docs_router, prefix="/api")
app.include_router(audit_router, prefix="/api")
app.include_router(voice_router, prefix="/api")


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
@app.get("/api/health", tags=["System"])
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
async def health_check(request: Request):
    profile = get_agency_profile()
    return {
        "status": "operational",
        "mode": "AIR-GAPPED CPU-ONLY",
        "agency": profile.get("agency_name", "—"),
        "unit": profile.get("unit_code", "—"),
    }
