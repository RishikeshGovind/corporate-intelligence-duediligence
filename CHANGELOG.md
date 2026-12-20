# Changelog

## 0.1.0 (2026-12-20)
- Completed mandatory 21-repository audit (`docs/REPOSITORY_AUDIT.md`, `docs/DATA_LICENSING.md`, `THIRD_PARTY_NOTICES.md`).
- Built FastAPI + SQLAlchemy + Alembic modular monolith backend and Next.js + Tailwind + React Flow frontend with Docker Compose.
- Implemented official UK Companies House REST API connector with token-bucket rate limiting, pagination, and raw JSON caching.
- Implemented BODS v0.4 ownership graph, recursive corporate PSC traversal, cycle detection, and person entity resolution.
- Implemented official sanctions (UK/UN/OFAC/EU) & PEP screening engine with false-positive reduction and human-review statuses.
- Implemented immutable evidence store, mechanical citation validator, hash-chained audit trail, and HTML/PDF/JSON/CSV report exports.
- Implemented interchangeable AI provider (`none` deterministic / `ollama` / `openai_compatible`), SSRF/injection guards, and 28-test verification suite.
