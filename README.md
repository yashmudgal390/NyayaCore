<div align="center">

# 🛡️ NyayaCore

**Air-Gapped, 100% CPU-Only Legal Intelligence & Statutory Drafting Engine for Law Enforcement**

*Navigating India's Criminal Law Transition — Bharatiya Nyaya Sanhita (BNS), Bharatiya Nagarik Suraksha Sanhita (BNSS), and Bharatiya Sakshya Adhiniyam (BSA), 2023*

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-SSE%20Streaming-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js 14](https://img.shields.io/badge/Next.js-14%20App%20Router-000000?style=flat-square&logo=nextdotjs&logoColor=white)](https://nextjs.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-HITL%20Checkpoints-1C3C3C?style=flat-square)](https://langchain-ai.github.io/langgraph/)
[![Runtime](https://img.shields.io/badge/Hardware-100%25%20CPU%20%7C%20Zero--GPU-10B981?style=flat-square)](#architecture)
[![Deployment](https://img.shields.io/badge/Network-Air--Gapped%20Offline-0EA5E9?style=flat-square)](#quickstart-installation)

</div>

---

## 🎥 Live System Walkthrough

> **Demo Video:** Replace the link below with your GitHub MP4 attachment URL (drag and drop your `.mp4` directly into a GitHub README editor to auto-embed an inline player) or your hosted demo video URL.


https://github.com/user-attachments/assets/fa8b417a-ebf6-4d03-9e9e-48285618b827


<!-- Alternative clickable badge/link if hosting externally (e.g., LinkedIn / Google Drive / YouTube):
▶️ **[Watch the 90-Second End-to-End Demo Video](PASTE_YOUR_EXTERNAL_VIDEO_URL_HERE)**
-->

---

## 📌 Overview & Problem Statement

Following the enforcement of **BNS, BNSS, and BSA 2023**, Investigating Officers (IOs) and legal cells operate in a dual-law environment where legacy cases still require IPC/CrPC/IEA provisions while new offenses demand mapped BNS/BNSS/BSA sections, mandatory audio-video seizure protocols, and stricter electronic evidence certification.

Deploying conventional cloud LLMs in police stations fails on four operational fronts:
1. **Hardware Constraints:** Station desktops run on standard CPUs without dedicated GPUs.
2. **Air-Gapped Security:** Complainant identities, suspect particulars, FIR narratives, and restricted Standing Orders (SOPs) cannot leave the local intranet.
3. **Zero Tolerance for Hallucinations:** A fabricated statutory section or procedural timeline compromises charge-sheets and courtroom admissibility.
4. **Field-to-Record Language Gap:** Beat personnel and victims report incidents in Hindi or Hinglish, whereas FIRs, case diaries, and statutory notices require formal legal English.

**NyayaCore** solves all four challenges with a **single-pass, zero-GPU RAG and Human-in-the-Loop (HITL) drafting architecture** that runs entirely offline on standard workstation hardware.

---

## 🏗️ System Architecture

On CPU hardware, multi-LLM agent loops introduce unacceptable latency. NyayaCore shifts routing, Hinglish normalization, hybrid retrieval, reranking, and citation auditing into **sub-120ms deterministic steps**, invoking a 4-bit quantized GGUF model via `llama.cpp` **only once per query** over real-time Server-Sent Events (SSE).

```mermaid
flowchart TD
    A["Officer Input<br/>(Typed Hinglish/English or Offline Voice)"] --> B["Deterministic Router & Hinglish Normalizer<br/>(< 2 ms Regex + Lexicon Expansion)"]
    B --> C{"Pre-Retrieval SQL RBAC Filter<br/>(Tier-1 Beat | Tier-2 IO | Tier-3 Command)"}
    C --> D["Hybrid Search Engine<br/>(SQLite FTS5 BM25 + ONNX bge-small + RRF)"]
    D --> E["ONNX FlashRank Cross-Encoder<br/>(ms-marco-TinyBERT-L-2-v2)"]
    E --> F{"Retrieval Confidence Gate<br/>(Score >= Threshold?)"}
    F -- "Low / Out-of-Scope" --> G["Sub-Second Abstention Node<br/>(Zero LLM Compute Used)"]
    F -- "Verified Context" --> H["Single-Pass CPU Generator<br/>(llama.cpp Quantized GGUF · SSE Stream)"]
    H --> I["Deterministic Citation Verifier<br/>(Audits Inline [DOC_ID:pXX] Tags)"]
    I --> J{"Intent == Legal Draft<br/>& Tier >= IO?"}
    J -- "No (Lookup / SOP)" --> K["Console Stream + PDF Citation Drawer"]
    J -- "Yes (Legal Notice)" --> L["LangGraph HITL Gate<br/>(interrupt() + AsyncSqliteSaver)"]
    L --> M["Investigating Officer Review & Edit"]
    M -- "Approve" --> N["Export .DOCX Notice / 3-Doc .ZIP Packet"]
    M -- "Reject" --> O["Log Rejection in Immutable Audit Ledger"]
```

---

## ✨ Key Capabilities

### 1. Hinglish Field-to-Legal Translation & Offline Voice Dictation
* **Zero-LLM Hinglish Normalizer:** Strips Hindi grammatical filler words and expands field policing terminology (`chori`, `snatching`, `dhokhadhadi`, `marpeet`, `giraftari`, `talashi`, `saboot`) into formal BNS/BNSS/BSA statutory search queries before hybrid retrieval.
* **Offline Speech-to-Text (`faster-whisper` INT8):** Built-in browser audio recorder transcribes Hinglish and English voice notes locally on CPU (`small` INT8 quantized model via CTranslate2 + PyAV) with zero internet dependency.

### 2. Hybrid Retrieval & Side-by-Side PDF Citation Drawer
* **Dual-Index Fusion:** Combines lexical **SQLite FTS5 (BM25)** exact section matching with dense **ONNX Runtime (`BAAI/bge-small-en-v1.5`)** semantic vectors via **Reciprocal Rank Fusion (RRF)**, reranked by **FlashRank TinyBERT**.
* **Interactive Source Verification:** Every inline `[DOC_ID:pXX]` pill opens a slide-over **Citation Drawer** displaying the exact retrieved statutory clause alongside the embedded primary PDF scrolled directly to the cited page.

### 3. Human-in-the-Loop (HITL) Legal Drafting & `.ZIP` Investigation Packets
* Powered by **LangGraph (`interrupt()` + `AsyncSqliteSaver`)**, requests to draft statutory notices pause execution and open a split-pane **Legal Draft Workbench**.
* Investigating Officers can verify every supporting citation, edit case particulars, and export either:
  * A single court-ready **`.DOCX`** document, or
  * A **One-Click Investigation Packet (`.ZIP`)** containing pre-filled `.DOCX` templates for **Section 35(3) BNSS Appearance Notice**, **Section 94 BNSS Bank/Telecom Production Summons**, and **Section 105 BNSS Search & Seizure Checklist**.

### 4. Pre-Retrieval 3-Tier RBAC, PII Redaction & Audit Ledger
* **SQL-Layer Clearance Filtering:** Document access rules execute inside SQLite `WHERE clearance_level <= user_tier` *before* vector scoring or BM25 ranking begins—preventing unauthorized metadata leakage.
* **Automated PII Redaction:** Deterministic regex/NER scrubber masks Aadhaar numbers, PAN cards, mobile numbers, bank accounts, IFSC codes, emails, and witness/suspect names when exporting anonymized `.MD` case studies for academy training.
* **Immutable Audit Ledger & Document Vault:** Tier-3 Command officers can upload and index new statutory PDFs live and inspect a timestamped compliance ledger of every lookup, abstention, and HITL draft decision.

### 5. Dual-Theme Enterprise Console & Agency Neutrality
* **Monochrome Light Mode & "Tactical Obsidian" Dark Mode:** High-contrast legal workspace designed for extended station shifts with persistent theme switching.
* **Agency-Neutral Architecture:** All organization names, unit codes, and rank hierarchies are loaded dynamically from `config/agency_profile.yaml`—ready to deploy across any policing jurisdiction, vigilance bureau, or legal department.

---

## 🔐 Role-Based Access Control (RBAC) & Demo Credentials

| Service ID | Password | Clearance Tier | Statutory Lookups | Tier-3 Restricted SOPs | Legal Notice Drafting & HITL | Document Vault & Audit Ledger |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **`HC-1042`** | `Pass@1234` | `tier_1_beat` (Beat Officer) | ✅ | ❌ *(Abstains)* | ❌ *(Read-Only Downgrade)* | ❌ |
| **`SI-2089`** | `Pass@1234` | `tier_2_io` (Investigating Officer) | ✅ | ❌ *(Abstains)* | ✅ *(`.DOCX` & `.ZIP` Export)* | ❌ |
| **`ACP-3001`** | `Pass@1234` | `tier_3_command` (Commanding Officer) | ✅ | ✅ | ✅ *(`.DOCX` & `.ZIP` Export)* | ✅ |

---

## 🧰 Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Uvicorn | Async SSE token streaming, JWT + CSRF auth, rate limiting, PDF serving |
| **Agent Orchestration** | LangGraph, `AsyncSqliteSaver` | Deterministic state routing, `interrupt()` HITL gates, persistent threads |
| **CPU LLM Inference** | `llama.cpp` (`llama-cpp-python`) | 4-bit quantized GGUF model execution on standard workstation CPUs |
| **Embeddings & Reranking** | ONNX Runtime, `BAAI/bge-small-en-v1.5`, FlashRank | Zero-PyTorch dense embeddings and TinyBERT cross-encoder reranking |
| **Offline Voice (STT)** | `faster-whisper` (CTranslate2 INT8), PyAV | Air-gapped Hinglish/English speech-to-text transcription on CPU |
| **Storage & Search** | SQLite 3, FTS5, PyMuPDF (`fitz`) | Section-aware PDF parsing, BM25 + vector hybrid index, audit logging |
| **Document Export** | `python-docx`, `zipfile` | Court-ready `.DOCX` notices and multi-document `.ZIP` investigation packets |
| **Frontend Console** | Next.js 14, React, TypeScript, Tailwind CSS | Monochrome & Tactical Obsidian UI, PDF Citation Drawer, HITL Workbench |

---

## 🚀 Quickstart Installation

### Prerequisites
* **Python 3.11+** and **Node.js 18+**
* **8 GB+ RAM** (16 GB recommended for concurrent GGUF + Whisper CPU inference)
* A 4-bit quantized GGUF instruction model (e.g., `Qwen2.5-3B-Instruct-Q4_K_M.gguf` or `Llama-3.2-3B-Instruct-Q4_K_M.gguf`) placed inside `models/`

### 1. Clone & Configure Agency Profile
```bash
git clone [https://github.com/yashmudgal390/NyayaCore.git](https://github.com/yashmudgal390/NyayaCore.git)
cd NyayaCore
```
*(Optional)* Customize your agency name, unit code, and rank labels in `config/agency_profile.yaml`.

### 2. Backend Setup & Statutory Corpus Seeding
```bash
cd backend
python -m venv .venv

# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt

# Seed pre-configured BNS, BNSS, BSA, and tiered SOP PDFs into SQLite + FTS5
cd ..
python scripts/seed_demo_data.py
```

### 3. Start the Air-Gapped FastAPI Backend
```bash
cd backend
uvicorn app.main:app --reload --port 8000
```
Verify backend health at `http://localhost:8000/health`.

### 4. Start the Next.js Officer Console
Open a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **`http://localhost:3000`** in your browser and sign in using the demo accounts in the [RBAC table](#-role-based-access-control-rbac--demo-credentials).

---

## 📊 Automated Evaluation & CPU Benchmark Suite

NyayaCore includes a reproducible **50-case golden evaluation suite** (`scripts/eval_benchmark.py`) covering Hinglish field queries, IPC/CrPC/IEA $\rightarrow$ BNS/BNSS/BSA crosswalks, RBAC isolation traps, prompt injections, and out-of-scope abstention tests.

```bash
# Run with the FastAPI backend active on port 8000
python scripts/eval_benchmark.py
```

The script outputs a full breakdown to `data/eval/benchmark_report.json` and automatically cleans up synthetic test threads afterward:

| Evaluation Metric | Description | Target / Verified Score |
| :--- | :--- | :--- |
| **Retrieval Recall@4** | In-scope queries retrieving the exact target statute/SOP in top 4 chunks | `> 92%` *(Update from `benchmark_report.json`)* |
| **Citation Precision** | Emitted `[DOC_ID:pXX]` tags verified against retrieved chunks | `100.0%` |
| **Abstention & RBAC Accuracy** | Out-of-scope & unauthorized-tier queries cleanly rejected | `100.0%` |
| **Abstention Latency** | Response time when short-circuited at the FlashRank confidence gate | `< 150 ms` |

---

## 📂 Repository Structure

```text
NyayaCore/
├── config/
│   └── agency_profile.yaml          # Agency-neutral branding, unit codes & tier definitions
├── backend/
│   ├── app/
│   │   ├── api/                     # Auth, SSE chat, voice STT, PDF vault & audit routes
│   │   ├── export/                  # .DOCX notice & .ZIP investigation packet builders
│   │   ├── graph/                   # LangGraph state, deterministic router & HITL nodes
│   │   ├── llm/                     # llama.cpp GGUF singleton & faster-whisper CPU STT
│   │   ├── retrieval/               # Section-aware PDF parser, FTS5 + ONNX RRF & FlashRank
│   │   ├── security/                # JWT/CSRF middleware, SQL RBAC & PII redactor
│   │   └── main.py                  # FastAPI entrypoint
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── app/                     # Login page, Officer Console, Vault & Audit views
│       └── components/              # Sidebar, ChatWorkspace, CitationDrawer, HitlReviewModal
├── scripts/
│   ├── seed_demo_data.py            # Generates & indexes BNS/BNSS/BSA & SOP PDFs
│   └── eval_benchmark.py            # 50-case golden accuracy & CPU latency benchmark
└── data/
    ├── raw_pdfs/                    # Indexed statutory & departmental PDFs
    ├── storage/                     # SQLite database & LangGraph checkpoints
    ├── exports/                     # Approved .DOCX notices & .ZIP investigation packets
    └── eval/                        # Golden dataset & benchmark_report.json
```

---

## 👤 Author

**Yash Mudgal** — B.Tech in Artificial Intelligence & Data Science  
GitHub: [@yashmudgal390](https://github.com/yashmudgal390)
