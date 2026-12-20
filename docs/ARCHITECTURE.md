# Architecture

The platform is structured as a **modular monolith** in Python 3.12+ (FastAPI + async SQLAlchemy + Alembic) paired with a Next.js / TypeScript / Tailwind / React Flow frontend.

## Backend Modules (`backend/app/`)

1. **`connectors/`** — Official UK Companies House REST API client (`companies_house.py`) with 600 req / 5 min token-bucket rate limiting, full list pagination, raw JSON caching (`api_cache`), and company disambiguation (`identification.py`).
2. **`ownership/`** — BODS v0.4-compatible models (`bods.py`) and recursive `networkx` UBO graph traversal (`graph.py`) with circular ownership detection, indirect economic interest calculation (explicitly marked as non-proof of legal control), overseas entity handling, and super-secure/exempt PSC warnings.
3. **`resolution/`** — Deterministic + fuzzy person entity resolution (`resolver.py`) distinguishing genuine identity matches from namesakes via DOB/nationality/officer ID, plus connected-company network analysis.
4. **`screening/`** — Official public sanctions parsers (`sources.py` for UK FCDO, UN XML, OFAC SDN CSV), multi-attribute sanctions matching & false-positive reduction (`matcher.py`), and PEP screening (`pep.py`).
5. **`evidence/`** — Immutable `EvidenceRecord` store, mechanical citation validator (`validate_claims_against_evidence`), and SHA-256 hash-chained append-only `AuditEvent` log (`store.py`).
6. **`analysis/`** — Deterministic financial/filing/charge/insolvency analysis (`financials.py`) and structured adverse-information models (`adverse.py`).
7. **`reporting/`** — Self-contained HTML (Jinja2 autoescaped), PDF (WeasyPrint), JSON, and CSV evidence register exports (`generator.py`).
8. **`agent/`** — Interchangeable LLM provider (`provider.py`), strict read-only tool allowlist & SSRF/injection guards (`tools.py`), and mechanically validated brief generator (`orchestrator.py`).
9. **`review/` & `auth/`** — Mandatory human-review workflow (`service.py`) and role-based access control (`dependencies.py`) ensuring only human `reviewer` actors can record finding decisions.
