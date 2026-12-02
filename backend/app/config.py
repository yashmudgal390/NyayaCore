"""
NyayaCore – Pydantic Settings & YAML Agency Profile Loader
==========================================================
All configuration is loaded from environment variables (with
.env fallback) and config/agency_profile.yaml. No hardcoded
organizational identifiers anywhere in source code.
"""
from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# ---------------------------------------------------------------------------
# Base directories
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parents[1]          # backend/
PROJECT_ROOT = ROOT_DIR.parent                           # nyayacore/
CONFIG_PATH = PROJECT_ROOT / "config" / "agency_profile.yaml"
DATA_DIR = PROJECT_ROOT / "data"
STORAGE_DIR = DATA_DIR / "storage"
EXPORTS_DIR = DATA_DIR / "exports"
RAW_PDFS_DIR = DATA_DIR / "raw_pdfs"

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
RAW_PDFS_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# YAML agency profile loader
# ---------------------------------------------------------------------------
def _load_yaml_profile() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        with CONFIG_PATH.open("r", encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    return {}


@lru_cache(maxsize=1)
def get_agency_profile() -> dict[str, Any]:
    """Return the parsed agency_profile.yaml (cached after first load)."""
    return _load_yaml_profile()


def _get_or_create_jwt_secret() -> str:
    env_secret = os.getenv("NYAYACORE_JWT_SECRET")
    if env_secret:
        return env_secret
    secret_file = STORAGE_DIR / ".jwt_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if val:
            return val
    val = secrets.token_hex(48)
    secret_file.write_text(val, encoding="utf-8")
    return val


# ---------------------------------------------------------------------------
# Pydantic settings (env-driven, .env optional)
# ---------------------------------------------------------------------------
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Security ---
    jwt_secret: str = Field(
        default_factory=_get_or_create_jwt_secret,
        alias="NYAYACORE_JWT_SECRET",
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    max_login_attempts: int = 5
    login_lockout_seconds: int = 300
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536
    argon2_parallelism: int = 2

    # --- Database ---
    db_path: Path = STORAGE_DIR / "nyayacore.db"
    checkpoints_db_path: Path = STORAGE_DIR / "checkpoints.db"

    # --- Embeddings ---
    embedder_model: str = "BAAI/bge-small-en-v1.5"
    embed_dim: int = 384

    # --- Reranking ---
    reranker_model: str = "ms-marco-TinyBERT-L-2-v2"
    rerank_top_n: int = 10
    rerank_final_n: int = 4
    score_threshold: float = 0.28

    # --- Retrieval ---
    top_k_bm25: int = 20
    top_k_dense: int = 20
    rrf_k: int = 60

    # --- LLM ---
    llm_model_path: Path = PROJECT_ROOT / "models" / "qwen2.5-3b-instruct-q4_k_m.gguf"
    llm_n_ctx: int = 3072
    llm_n_threads: int | None = None   # None = auto physical cores
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1024
    llm_repeat_penalty: float = 1.1

    # --- CORS ---
    allowed_origins: list[str] = ["http://localhost:3000"]

    # --- Rate limiting ---
    rate_limit_per_minute: int = 60

    @field_validator("llm_n_threads", mode="before")
    @classmethod
    def auto_threads(cls, v: Any) -> int | None:
        if v is None or v == "null":
            try:
                import os as _os
                cores = _os.cpu_count() or 4
                # Prefer physical cores only (approximate: half of logical)
                # On a CPU node this keeps hyperthreading from hurting throughput
                return max(1, cores // 2)
            except Exception:
                return 4
        return int(v)

    # Merge YAML profile overrides at load time
    def merge_yaml_overrides(self) -> None:
        profile = get_agency_profile()
        llm_cfg = profile.get("llm", {})
        ret_cfg = profile.get("retrieval", {})
        sec_cfg = profile.get("security", {})

        if "model_path" in llm_cfg:
            self.llm_model_path = PROJECT_ROOT / llm_cfg["model_path"]
        if "n_ctx" in llm_cfg:
            self.llm_n_ctx = llm_cfg["n_ctx"]
        if "temperature" in llm_cfg:
            self.llm_temperature = llm_cfg["temperature"]
        if "max_tokens" in llm_cfg:
            self.llm_max_tokens = llm_cfg["max_tokens"]
        if "score_threshold" in ret_cfg:
            self.score_threshold = ret_cfg["score_threshold"]
        if "rerank_final_n" in ret_cfg:
            self.rerank_final_n = ret_cfg["rerank_final_n"]
        if "access_token_expire_minutes" in sec_cfg:
            self.access_token_expire_minutes = sec_cfg["access_token_expire_minutes"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.merge_yaml_overrides()
    return s


# ---------------------------------------------------------------------------
# RBAC tier definitions (derived from profile)
# ---------------------------------------------------------------------------
TIER_HIERARCHY: dict[str, list[str]] = {
    "tier_1_beat": ["tier_1_beat"],
    "tier_2_io": ["tier_1_beat", "tier_2_io"],
    "tier_3_command": ["tier_1_beat", "tier_2_io", "tier_3_command"],
}


def allowed_tiers_for(clearance: str) -> list[str]:
    """Return the list of clearance_tier values a given officer may access."""
    return TIER_HIERARCHY.get(clearance, ["tier_1_beat"])

