<div align="center">

# Open Corporate Intelligence & Due Diligence Platform

**An evidence-first, public-data-only UK corporate intelligence, beneficial ownership, and due-diligence platform.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-black.svg)](https://nextjs.org/)
[![BODS v0.4](https://img.shields.io/badge/BODS-v0.4-orange.svg)](https://standard.openownership.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[Features](#key-capabilities) • [Architecture](#architecture) • [Quickstart](#quickstart) • [Configuration](#environment-configuration) • [Documentation](#documentation)

</div>

---

## Core Principles

- **Public Data Only:** Built exclusively around official public registries (UK Companies House REST API) and official government sanctions lists (UK FCDO, UN, OFAC SDN).
- **Evidence Before Interpretation:** Every factual claim links to an immutable `EvidenceRecord` with a SHA-256 content hash, source URL, and retrieval timestamp, backed by a hash-chained `AuditEvent` log.
- **No Autonomous Compliance Decisions:** Every investigation terminates in a mandatory human review queue (`pending_review`). AI agents cannot approve/reject entities, confirm sanctions matches, or alter reviewer decisions.
- **Zero-LLM Operation by Default:** All factual extraction, BODS v0.4 ownership tracing, entity resolution, sanctions screening, financial/insolvency analysis, and report generation run deterministically without any LLM. Optional local (Ollama / LM Studio) or OpenAI-compatible models only organise and explain verified evidence.

---

## Key Capabilities

| Area | What It Does |
| :--- | :--- |
| **Companies House Connector** | Async `httpx` client with 600 req / 5 min token-bucket rate limiting, full pagination completeness checks, raw JSON caching, and company disambiguation. |
| **UBO & Ownership Graphs** | BODS v0.4-compatible modelling and recursive `networkx` traversal with cycle detection, indirect economic interest calculation, overseas entity handling, and super-secure/exempt PSC warnings. |
| **Entity Resolution** | Deterministic + fuzzy person resolution (`rapidfuzz`, `unidecode`) distinguishing genuine identity matches from namesakes via DOB, nationality, and officer IDs. |
| **Sanctions & PEP Screening** | Official UK FCDO, UN XML, and OFAC SDN CSV parsers with rare-token blocking, multi-attribute matching, and false-positive reduction. |
| **Financial & Insolvency Analysis** | Automated extraction of filing history, charges, insolvency indicators, and structured adverse-information checks. |
| **Immutable Evidence & Audit Trail** | SHA-256 content-hashed evidence snapshots, mechanical citation validation (`validate_claims_against_evidence`), and append-only hash-chained audit logs. |
| **Multi-Format Reporting** | Self-contained HTML (Jinja2 autoescaped), PDF (WeasyPrint), JSON, and CSV evidence register exports. |
| **Interactive Investigation UI** | Next.js 15 + React Flow frontend for interactive ownership graphs, financials/filings inspection, evidence drawers, and guided human review. |

---

## Architecture

Structured as a **modular monolith** in Python 3.12+ (FastAPI + async SQLAlchemy + Alembic) paired with a Next.js 15 / TypeScript / Tailwind CSS / React Flow frontend.

```mermaid
flowchart LR
    UI["Next.js 15 + React Flow UI"] -->|"/api/v1"| API["FastAPI Modular Monolith"]

    subgraph Core["Deterministic Core"]
        API --> CH["Companies House Connector"]
        API --> UBO["BODS v0.4 Ownership Graph"]
        API --> RES["Entity Resolution"]
        API --> SCR["Sanctions & PEP Screening"]
        API --> FIN["Financial & Adverse Analysis"]
    end

    subgraph Governance["Evidence & Human Review"]
        Core --> EV["Immutable Evidence Store (SHA-256)"]
        EV --> REP["HTML / PDF / JSON / CSV Reports"]
        Core --> LLM["Optional Read-Only LLM Briefs"]
        LLM --> VAL["Mechanical Citation Validator"]
        VAL --> REV["Mandatory Human Review Queue"]
    end
```

### Tech Stack

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2 (Async), Alembic, Pydantic v2, `httpx`, `networkx`, `rapidfuzz`, WeasyPrint, Jinja2
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS v4, TanStack Query, React Flow (`@xyflow/react`), Lucide Icons
- **Storage & Infra:** PostgreSQL 16 / SQLite (`aiosqlite` for local dev & tests), Redis 7 (optional), Docker Compose

---

## Quickstart

### Option A: Docker Compose (Full Stack)

Runs PostgreSQL, Redis, the FastAPI backend, and the Next.js frontend together:

```bash
cp .env.example .env
# Add your free UK Companies House API key to .env (COMPANIES_HOUSE_API_KEY=...)
docker compose up --build
```

- **Frontend:** http://localhost:3000
- **Backend API & OpenAPI Docs:** http://localhost:8000/docs

### Option B: Local Development

#### 1. Backend

```bash
cp .env.example .env
# Add your free UK Companies House API key to .env (COMPANIES_HOUSE_API_KEY=...)

cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

#### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

- Runs at http://localhost:3000 (expects the backend at `http://localhost:8000`, configurable via `NEXT_PUBLIC_API_URL`).
- Type-check: `npm run lint` (`tsc --noEmit`).

#### 3. Run Backend Tests

```bash
cd backend
.venv/bin/pytest -v
```

---

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env` before running locally or with Docker Compose:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `COMPANIES_HOUSE_API_KEY` | Free API key from the [UK Companies House Developer Hub](https://developer.company-information.service.gov.uk/) | `""` |
| `DATABASE_URL` | Async SQLAlchemy URL (`sqlite+aiosqlite` locally, `postgresql+asyncpg` in Docker) | `sqlite+aiosqlite:///./data/opencorp.db` |
| `LLM_PROVIDER` | Optional AI provider (`none`, `ollama`, or `openai_compatible`) | `none` |
| `LLM_BASE_URL` / `LLM_MODEL` | Endpoint and model name when `LLM_PROVIDER` is enabled | `http://localhost:11434/v1` / `llama3.1:8b` |
| `ALLOW_NON_COMMERCIAL_DATASETS` | Guardrail preventing non-commercial datasets in commercial deployments | `false` |
| `ANALYST_API_TOKEN` / `REVIEWER_API_TOKEN` | RBAC tokens for analyst vs. reviewer actions (replace defaults in production) | `dev-analyst-token` / `dev-reviewer-token` |
| `APP_SECRET_KEY` | Application secret key (replace default when `APP_ENV=production`) | `dev-secret-change-in-production` |

---

## Project Structure

```text
.
├── backend/
│   ├── alembic/              # Database migrations
│   ├── app/
│   │   ├── agent/            # Optional LLM provider, read-only tools & citation-checked briefs
│   │   ├── analysis/         # Financial ratios, iXBRL, filings, anomalies & adverse info
│   │   ├── api/              # FastAPI v1 routers (health, companies, investigations, screening)
│   │   ├── auth/             # Analyst / reviewer RBAC dependencies
│   │   ├── connectors/       # UK Companies House client & company identification
│   │   ├── db/               # Async SQLAlchemy models & session management
│   │   ├── evidence/         # Immutable EvidenceRecord store & hash-chained AuditEvent log
│   │   ├── ownership/        # BODS v0.4 models & NetworkX UBO graph traversal
│   │   ├── reporting/        # HTML, PDF, JSON, and CSV report generators
│   │   ├── resolution/       # Person entity resolution & connected-company networks
│   │   ├── review/           # Deterministic stage-gate machine & human review service
│   │   └── screening/        # Sanctions list ingestion, matching & PEP screening
│   └── tests/                # Unit, integration, security/injection & benchmark tests
├── frontend/
│   └── src/                  # Next.js 15 App Router, React Flow ownership graph & review UI
├── docs/                     # Architecture, licensing, security & evaluation documentation
└── docker-compose.yml
```

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Repository Audit](docs/REPOSITORY_AUDIT.md)
- [Repo Deep Dive](docs/REPO_DEEP_DIVE.md)
- [Data Sources](docs/DATA_SOURCES.md)
- [Data Licensing](docs/DATA_LICENSING.md)
- [Security & Prompt Injection](docs/SECURITY.md)
- [Evaluation & Benchmarks](docs/EVALUATION.md)
- [Changelog](CHANGELOG.md)
- [Third-Party Notices](THIRD_PARTY_NOTICES.md)

---

## Disclaimer & Licence

This software is provided for lawful public-data corporate research and due-diligence workflows. It does **not** constitute legal, financial, or regulatory compliance advice, and all automated findings must be verified by a qualified human reviewer.

Released under the [MIT License](LICENSE). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party attributions and excluded licences.
