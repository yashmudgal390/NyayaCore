# NyayaCore

**Air-gapped, CPU-only Legal RAG & Drafting Platform for Law Enforcement**

> Built for investigative units, legal cells, and field officers. Zero external API calls. Zero GPU requirement. Zero telemetry.

---

## Quick Start

### 1. Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt

# Seed demo data (creates SQLite DB, demo users, and 3 synthetic PDFs)
python ..\scripts\seed_demo_data.py

# Start API server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Download a GGUF Model (required for LLM inference)

Place a GGUF quantized model at `models/qwen2.5-3b-instruct-q4_k_m.gguf`:

```bash
# Example using huggingface-hub (adjust model name as needed):
pip install huggingface-hub
python -c "from huggingface_hub import hf_hub_download; hf_hub_download('Qwen/Qwen2.5-3B-Instruct-GGUF', 'qwen2.5-3b-instruct-q4_k_m.gguf', local_dir='models')"
```

> Without a model, the retrieval and citation pipeline still works; LLM responses will show a placeholder message.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev    # → http://localhost:3000
```

---

## Demo Credentials (after seeding)

| Service ID | Password   | Clearance       | Capabilities |
|-----------|-----------|----------------|--------------|
| HC-1042   | Pass@1234 | Tier-1 Beat     | Public statutes, field checklists |
| SI-2089   | Pass@1234 | Tier-2 IO       | + Investigation SOPs, HITL drafting |
| ACP-3001  | Pass@1234 | Tier-3 Command  | + Restricted SOPs, PDF upload, Audit log |

---

## Architecture Overview

```
[Officer Browser] ←→ [Next.js 14 Frontend] ←→ [FastAPI Backend]
                                                      │
                        ┌─────────────────────────────┤
                        │                             │
                   [LangGraph                   [SQLite DB]
                    StateGraph]                  ├─ document_chunks (vectors)
                        │                        ├─ document_chunks_fts (BM25)
                   ┌────┴────┐                   ├─ users (Argon2id auth)
                   │         │                   └─ audit_logs (immutable)
              [ONNX BGE]  [llama-cpp]
              (embeddings) (GGUF LLM)
              [FlashRank]
              (reranker)
```

### RBAC Tiers

| Tier | Label | Document Access |
|------|-------|----------------|
| `tier_1_beat` | TIER-1 BEAT | `public_statute`, `field_checklist` |
| `tier_2_io` | TIER-2 IO | + `investigation_sop` + HITL drafting |
| `tier_3_command` | TIER-3 COMMAND | + `restricted_command_sop` + PDF upload + Audit |

**RBAC pre-filtering** runs inside SQLite (`WHERE clearance_tier IN (...)`) before any embedding or BM25 score is computed. Restricted documents never enter Python memory for unauthorized officers.

---

## Configuration

Edit `config/agency_profile.yaml` to set your agency name, jurisdiction, unit code, and rank titles. All UI labels and document prompts load from this file — no code changes needed for redeployment at different agencies.

---

## Security

- **Argon2id** password hashing (time_cost=3, memory_cost=64MB)
- **HttpOnly + SameSite=Strict** JWT cookies
- **Double-submit CSRF** header check on all state-changing routes
- **Prompt injection hardening** via `<officer_query>` XML delimiters
- **LangGraph STRICT_MSGPACK** deserialization
- **Immutable audit log** (SQL triggers block UPDATE/DELETE)
- **In-memory brute-force limiter** (5 attempts / 5 minutes per Service ID)

