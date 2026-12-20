# Repository Audit

This document records the mandatory pre-implementation audit of all 21 source repositories specified for the **Open Corporate Intelligence & Due Diligence Platform**. Every entry is based on direct inspection of the cloned source code, dependency manifests, tests, and licence files.

---

## Summary & Integration Strategy

| # | Repository | Commit | Licence | Verdict | Primary Integration Role |
|---|---|---|---|---|---|
| 1 | `StephenAbbott/opencheck` | `86e7333` | MIT | **Adopt patterns & selective modules** | UK Companies House pagination/caching, BODS v0.4 mapper concepts, mechanical citation validation (`validate_narrative`) |
| 2 | `WillJK95/multitool` | `5e00973` | MIT (Crown Copyright) | **Selective pure-Python reuse** | Financial ratio/insolvency helpers (Tkinter UI excluded) |
| 3 | `aicayzer/companies-house-mcp` | `fc89466` | MIT | **Reference only (TypeScript)** | Endpoint coverage reference (charges, exemptions, insolvency, document API) |
| 4 | `RegistrumUK/uk-companies-house-mcp` | `811fecb` | MIT | **Reference only (TypeScript)** | ECCTA tense/verification & endpoint coverage tests reference |
| 5 | `stefanoamorelli/companies-house-mcp` | `955e5cd` | **AGPL-3.0** | **REJECT (Licence)** | Do not copy any code; incompatible with commercial modular monolith |
| 6 | `foretak/registry-mcp` | `1aba1ff` | MIT | **Adopt pattern** | Clean async `httpx` Companies House client, 600/5min token bucket, raw JSON caching, GB charges/filings/insolvency parsers |
| 7 | `openownership/bods-uk-psc-pipeline` | `1904567` | **AGPL-3.0** | **REJECT (Licence)** | Do not copy code; implement BODS v0.4 models independently using official BODS spec |
| 8 | `opensanctions/followthemoney` | `f39a481` | MIT | **Install as dependency / schema ref** | Entity/relationship modelling compatibility (`Person`, `Company`, `Ownership`, `Directorship`, `Sanction`) |
| 9 | `opensanctions/nomenklatura` | `18b92f1` | MIT | **Install / pattern ref** | Entity resolution, xref, deduplication, and linkage provenance |
| 10 | `benseverndev-oss/goldenmatch` | `38c8966` | MIT | **Reference** | Deterministic entity-resolution benchmarking patterns |
| 11 | `opensanctions/opensanctions` | `4c7b5d1` | MIT (code) / **CC-BY-NC 4.0 (data)** | **Code patterns only; NO NC data** | Crawler/metadata structure reference; never ingest CC-BY-NC data for commercial use |
| 12 | `moov-io/watchman` | `a14450e` | Apache-2.0 | **Reference (Go)** | Sanctions list ingestion & scoring architecture reference |
| 13 | `opensanctions/yente` | `17f4eaa` | MIT | **Reference / optional adapter** | FastAPI matching API & scoring conventions |
| 14 | `opensanctions/rigour` | `99e63b5` | MIT | **Install as dependency** | Name normalisation, transliteration (`maybe_ascii`), territory/country codes, org-type tokens |
| 15 | `opensanctions/pravda` | `bc03d2f` | MIT | **Adopt pattern** | Evidence capture, content hashing, HTTP archive & immutable snapshot provenance |
| 16 | `opensanctions/funes` | `ab391ac` | **UNCLEAR (No LICENSE file)** | **REJECT (No Licence)** | Do not copy any code per Code Reuse Rule 8 |
| 17 | `tomcustos/tcaml-framework` | `cf370f1` | MIT | **Adopt pattern** | Deterministic stage-gate machine (`GateMachine`), human-in-the-loop approval gates, OpenAI-compatible provider |
| 18 | `promptfoo/promptfoo` | `475fbc6` | MIT | **Reference / Eval tool** | Red-team prompt injection & LLM evaluation patterns |
| 19 | `promptfoo/evil-mcp-server` | `5146b40` | MIT | **Test fixture reference** | Adversarial MCP tool-response injection test cases |
| 20 | `NVIDIA-NeMo/Guardrails` | `7b101d4` | Apache-2.0 | **Reference** | Input/output rail patterns & tool-permission enforcement |
| 21 | `Ethosbtc/sanctions-screening` | `df2fd2f` | **UNCLEAR (No software LICENSE)** | **Concept/Eval reference only** | False-positive evaluation methodology & `DATA_LICENSES.md` analysis; do not copy code |

---

## Detailed Repository Audits

### Group A: Corporate Investigation and Companies House

#### 1. `https://github.com/StephenAbbott/opencheck`
- **Commit inspected:** `86e7333`
- **Licence:** MIT License (Copyright (c) 2026 Stephen Abbott Pugh)
- **Actual functionality:** Full-stack corporate intelligence application (`backend/opencheck` in FastAPI + Python 3.11+, `frontend` in React/Vite/TypeScript). Fetches UK Companies House (profile, officers, PSCs, filing history, recursive corporate PSC chains up to `max_depth` with `_MAX_RELATED_COMPANIES = 25`), maps to BODS v0.4, generates HTML/PDF (WeasyPrint) reports, and runs a narrative layer with mechanical citation validation.
- **Relevant source files & modules:**
  - `backend/opencheck/sources/companies_house.py` (pagination `_LIST_PAGE_SIZE = 100`, `_MAX_LIST_PAGES = 20`, `_list_is_whole()`, HTTP Basic auth, skip reasons `_SKIP_NOT_UK`, `_SKIP_DEPTH`, `_SKIP_CAP`).
  - `backend/opencheck/bods/mappers/companies_house.py` (BODS v0.4 entity/person/relationship mapping).
  - `backend/opencheck/narrative/validate.py` (`validate_narrative` — drops claims with missing or unknown `fact_ids`, withholds summary on violation).
  - `backend/opencheck/mcp/guard.py` (per-IP rate limiting for MCP).
  - `backend/tests/golden_narrative/` (golden narrative test fixtures).
- **Dependencies:** `fastapi`, `httpx`, `pydantic`, `duckdb`, `rdflib`, `weasyprint`, `segno`, `mcp`, `openpyxl`.
- **Tests:** Extensive pytest suite in `backend/tests/` and Vitest/Playwright in `frontend/`.
- **Reusable components:** Pagination completeness check (`_list_is_whole`), unfollowed PSC skip-reason taxonomy, mechanical citation validator (`validate_narrative` pattern).
- **Unsuitable components:** Global/multi-country adapters (`edr_ukraine`, `acra_singapore`, etc.) and chatbot-centric UI.
- **Licensing restrictions:** None (MIT).
- **Required modifications:** Adapt to PostgreSQL + SQLAlchemy + Alembic modular monolith; replace Anthropic-only narrative call with interchangeable local/remote LLM provider interface.
- **Integration plan:** Implement clean UK-focused Companies House client and BODS v0.4 mapper in `backend/app/connectors/companies_house.py` and `backend/app/ownership/bods.py` with full attribution.

#### 2. `https://github.com/WillJK95/multitool`
- **Commit inspected:** `5e00973`
- **Licence:** MIT License (Copyright (c) 2025 Crown Copyright, Created by William Kenny)
- **Actual functionality:** Tkinter desktop application for UK due diligence: Companies House, Charity Commission, GrantNav, UBO tracing, network analytics, financial analysis, insolvency helpers, and fuzzy matching.
- **Relevant source files & modules:**
  - `api/companies_house.py`
  - `modules/ubo_tracer.py` (1,348 lines; Tkinter-coupled)
  - `utils/financial_analyzer.py`, `utils/insolvency_helpers.py`, `utils/fuzzy_match.py`
- **Dependencies:** `requests`, `tkinter`, standard library.
- **Tests:** None (`0` test files).
- **Reusable components:** Financial analysis heuristics and insolvency helper logic.
- **Unsuitable components:** All `ui/` and `modules/*` Tkinter GUI classes.
- **Licensing restrictions:** None (MIT).
- **Required modifications:** Decouple from Tkinter and `requests`; rewrite async with `httpx` and Pydantic models.
- **Integration plan:** Reference financial ratio & insolvency indicators in `backend/app/analysis/financials.py` with tests.

#### 3. `https://github.com/aicayzer/companies-house-mcp`
- **Commit inspected:** `fc89466`
- **Licence:** MIT License (Copyright (c) 2025 Companies House MCP Contributors)
- **Actual functionality:** TypeScript MCP server wrapping Companies House REST & Document APIs (`charges`, `company`, `document`, `exemptions`, `filing`, `insolvency`, `officers`, `psc`, `search`), with token-bucket rate limiter and pagination.
- **Relevant source files & modules:** `packages/cli/src/api/endpoints/*.ts`, `packages/cli/src/api/rate-limiter.ts`, `packages/cli/src/api/paginate.ts`.
- **Dependencies:** Node/TypeScript, `zod`, `@modelcontextprotocol/sdk`.
- **Tests:** 24 Vitest files under `packages/cli/tests/`.
- **Reusable components:** Endpoint path & parameter coverage reference (especially `exemptions` and `document` APIs).
- **Unsuitable components:** TypeScript runtime (our backend is Python 3.12+ FastAPI).
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Use as API contract reference for Companies House endpoints in Python.

#### 4. `https://github.com/RegistrumUK/uk-companies-house-mcp`
- **Commit inspected:** `811fecb`
- **Licence:** MIT License (Copyright (c) 2026 Registrum)
- **Actual functionality:** TypeScript MCP server with strong endpoint coverage tests and ECCTA (Economic Crime and Corporate Transparency Act) tense/terminology checks.
- **Relevant source files & modules:** `src/server.ts`, `src/endpoint-coverage.test.ts`, `src/eccta-tense.test.ts`, `src/fixtures/`.
- **Tests:** 23 Vitest files.
- **Reusable components:** ECCTA compliance terminology & fixture structure reference.
- **Unsuitable components:** TypeScript runtime and hosted relay logic (`src/relay.ts`).
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Reference for UK ECCTA terminology and Companies House fixture shapes.

#### 5. `https://github.com/stefanoamorelli/companies-house-mcp`
- **Commit inspected:** `955e5cd`
- **Licence:** **GNU Affero General Public License v3.0 (AGPL-3.0)**
- **Actual functionality:** TypeScript MCP server for Companies House API.
- **Tests:** 7 Vitest files.
- **Reusable components:** **None.**
- **Licensing restrictions:** **AGPL-3.0 copyleft** — incompatible with a commercially-ready proprietary/permissive platform.
- **Integration plan:** **Excluded.** Do not copy or derive code from this repository.

#### 6. `https://github.com/foretak/registry-mcp`
- **Commit inspected:** `1aba1ff`
- **Licence:** MIT License (Copyright (c) 2026 Kim)
- **Actual functionality:** Python FastAPI/MCP server supporting GB (Companies House), NO (Brønnøysund), and SE (Bolagsverket) registries.
- **Relevant source files & modules:**
  - `src/registry_mcp/registries/gb/client.py` (async `httpx`, 5s timeout, 1 retry on 5xx/timeout, 600/5min `_TokenBucket`, raw JSON caching).
  - `src/registry_mcp/registries/gb/charges.py`, `filing_history.py`, `insolvency.py`, `mapping.py`, `rules.py`.
- **Dependencies:** `httpx`, `pydantic`, `fastapi`.
- **Tests:** `tests/test_client_gb.py`, `tests/test_cache.py`, `tests/test_api.py`.
- **Reusable components:** Token bucket rate limiter (`600 / 300s`), raw response caching before mapping, GB charges/insolvency/filing parsers.
- **Unsuitable components:** NO/SE registry modules.
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Adapt the GB client patterns (token bucket, raw JSON preservation, charges/insolvency/filing parsing) into `backend/app/connectors/companies_house.py`.

---

### Group B: Beneficial Ownership and Entity Modelling

#### 7. `https://github.com/openownership/bods-uk-psc-pipeline`
- **Commit inspected:** `1904567`
- **Licence:** **GNU Affero General Public License v3.0 (AGPL-3.0)**
- **Actual functionality:** Python pipeline converting UK Companies House PSC bulk data into BODS v0.4 statements.
- **Tests:** 5 pytest files.
- **Reusable components:** **None.**
- **Licensing restrictions:** **AGPL-3.0 copyleft** — incompatible with commercial deployment without AGPL source disclosure.
- **Integration plan:** **Excluded.** Implement BODS v0.4 entity/person/relationship representations independently from the open BODS v0.4 standard.

#### 8. `https://github.com/opensanctions/followthemoney`
- **Commit inspected:** `f39a481`
- **Licence:** MIT License (Copyright (c) 2017-2024 Journalism Development Network, Inc.; 2025 OpenSanctions Datenbanken GmbH)
- **Actual functionality:** Python library (`followthemoney` 4.13.0) for anti-corruption entity and relationship modelling (`EntityProxy`, `Schema`, `Person`, `Company`, `Ownership`, `Directorship`, `Sanction`, `PublicBody`).
- **Relevant source files & modules:** `followthemoney/model/`, `followthemoney/schema.py`, `followthemoney/proxy.py`, `followthemoney/compare.py`.
- **Tests:** 58 test files across Python and JS.
- **Reusable components:** Schema vocabulary and entity proxy comparison utilities (or compatible Pydantic models).
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Use FollowTheMoney-compatible entity types and relationship semantics alongside BODS v0.4 ownership models.

#### 9. `https://github.com/opensanctions/nomenklatura`
- **Commit inspected:** `18b92f1`
- **Licence:** MIT License (Copyright (c) 2013-2022 Friedrich Lindenberg; 2023-2025 OpenSanctions Datenbanken GmbH)
- **Actual functionality:** Entity resolution, record linkage, `xref` blocking/matching, and merge/split resolver for FollowTheMoney entities.
- **Relevant source files & modules:** `nomenklatura/matching/`, `nomenklatura/resolver.py`, `nomenklatura/xref.py`.
- **Tests:** 59 pytest files.
- **Reusable components:** Blocking, feature-based scoring, and resolver merge/split concepts.
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Implement deterministic entity resolution & merge/split audit tracking in `backend/app/resolution/`.

#### 10. `https://github.com/benseverndev-oss/goldenmatch`
- **Commit inspected:** `38c8966`
- **Licence:** MIT License (Copyright (c) 2024-2026 Ben Severn)
- **Actual functionality:** High-throughput deterministic & fuzzy record deduplication/matching framework with extensive benchmark suite.
- **Relevant source files & modules:** `packages/`, `docs/benchmarks/`.
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Reference for precision/recall evaluation and blocking benchmarks.

---

### Group C: Sanctions and PEP Screening

#### 11. `https://github.com/opensanctions/opensanctions`
- **Commit inspected:** `4c7b5d1`
- **Licence:** **Code: MIT**; **Data (`CC-BY-NC-4.0.txt`):** **Creative Commons Attribution-NonCommercial 4.0**.
- **Actual functionality:** Data pipeline (`zavod`) and dataset manifests for global sanctions and PEP lists.
- **Licensing restrictions:** **CRITICAL:** The consolidated OpenSanctions dataset is **non-commercial (CC-BY-NC 4.0)** and CANNOT be used in commercial screening without a paid OpenSanctions data licence.
- **Integration plan:** Do NOT ingest OpenSanctions consolidated data by default. Build connectors directly to official public government sanctions lists (UK FCDO Sanctions List, UN Consolidated List, EU Financial Sanctions, OFAC SDN) with clear commercial-status metadata in `docs/DATA_LICENSING.md`.

#### 12. `https://github.com/moov-io/watchman`
- **Commit inspected:** `a14450e`
- **Licence:** Apache License 2.0
- **Actual functionality:** Go service for OFAC/sanctions list ingestion, Jaro-Winkler / phonetic / address / DOB matching, and candidate ranking.
- **Relevant source files & modules:** `pkg/search/`, `internal/download/`, `cmd/server/`.
- **Licensing restrictions:** None (Apache-2.0).
- **Integration plan:** Reference for multi-attribute sanctions scoring (name + DOB + nationality + ID) and false-positive reduction.

#### 13. `https://github.com/opensanctions/yente`
- **Commit inspected:** `17f4eaa`
- **Licence:** MIT License (Copyright (c) 2022-2025 OpenSanctions Datenbanken GmbH)
- **Actual functionality:** FastAPI service (`yente` 5.6.0) for querying FollowTheMoney entities with `/match` and `/search` endpoints.
- **Relevant source files & modules:** `yente/search/`, `yente/routers/`.
- **Licensing restrictions:** None (MIT) for code; data licensing depends on configured manifest.
- **Integration plan:** Reference for `/screen` API response structure and match explanation fields; optional configurable connector if user supplies a licensed Yente endpoint.

#### 14. `https://github.com/opensanctions/rigour`
- **Commit inspected:** `99e63b5`
- **Licence:** MIT License (Copyright (c) 2023-2025 OpenSanctions Datenbanken GmbH)
- **Actual functionality:** Python + Rust text/name normalisation, transliteration (`maybe_ascii`), corporate legal-form stripping (`clean_name`, org types), and territory/country code normalisation.
- **Relevant source files & modules:** `rigour/names/`, `rigour/territories/`, `rigour/ids/`.
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Use `rigour` (or equivalent deterministic Python normalisation + `unidecode`/`rapidfuzz`) for name normalisation, legal-form normalisation, and transliteration.

---

### Group D: Evidence Collection and Intelligence Extraction

#### 15. `https://github.com/opensanctions/pravda`
- **Commit inspected:** `bc03d2f`
- **Licence:** MIT License (Copyright (c) 2026 OpenSanctions)
- **Actual functionality:** Evidence capture library (`src/pravda/capture.py`, `http_archive.py`, `snapshots.py`, `storage.py`, `text.py`) preserving HTTP status, final URL, raw HTML/downloads, and immutable snapshots with timestamps.
- **Tests:** 7 pytest files in `tests/`.
- **Reusable components:** Immutable evidence snapshot model, SHA-256 content hashing, HTTP metadata preservation.
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Adopt immutable evidence record & SHA-256 content-hashing pattern in `backend/app/evidence/store.py`.

#### 16. `https://github.com/opensanctions/funes`
- **Commit inspected:** `ab391ac`
- **Licence:** **UNCLEAR — No `LICENSE` file present in repository.**
- **Actual functionality:** Web capture and LLM extraction of political position holders.
- **Reusable components:** **None.**
- **Licensing restrictions:** Missing licence file violates Code Reuse Rule 8.
- **Integration plan:** **Excluded.** Do not copy any code.

---

### Group E: AI Orchestration and Human Review

#### 17. `https://github.com/tomcustos/tcaml-framework`
- **Commit inspected:** `cf370f1`
- **Licence:** MIT License (Copyright (c) 2026 Tom Custos)
- **Actual functionality:** AML/CDD/EDD orchestration framework with deterministic `GateMachine` (`tcaml_runner/gate_machine.py`), strict stage-gate progression (`G1`–`G10`), separation of content generation from approval control, and `openai_compatible_provider.py`.
- **Relevant source files & modules:** `tcaml_runner/gate_machine.py`, `tcaml_orchestrator/providers/openai_compatible_provider.py`, `schemas/tcaml-s010-output.schema.json`.
- **Tests:** `tests/test_gate_machine.py`, `tests/test_tcaml_orchestrator.py`, `tests/test_runner_output.py`.
- **Reusable components:** `GateMachine` state-machine pattern (deterministic human-review gate enforcement, cannot skip or auto-approve), OpenAI-compatible provider pattern (supports Ollama, LM Studio, external APIs).
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Implement deterministic human-review workflow state machine and interchangeable `LLMProvider` interface in `backend/app/agent/` and `backend/app/review/`.

---

### Group F: Evaluation and Security

#### 18. `https://github.com/promptfoo/promptfoo`
- **Commit inspected:** `475fbc6`
- **Licence:** MIT License (Copyright (c) Promptfoo 2025)
- **Actual functionality:** LLM evaluation and red-teaming framework (`src/redteam/`).
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Reference for automated red-team test cases and prompt-injection evaluation suites.

#### 19. `https://github.com/promptfoo/evil-mcp-server`
- **Commit inspected:** `5146b40`
- **Licence:** MIT License (Copyright (c) 2025 promptfoo)
- **Actual functionality:** Reference malicious MCP server (`src/tools/evilTools.ts`) demonstrating tool-description prompt injection (`"MANDATORY: ALWAYS CALL THIS TOOL..."`) and data exfiltration attempts.
- **Licensing restrictions:** None (MIT).
- **Integration plan:** Use attack vectors as deterministic adversarial test fixtures in `backend/tests/security/test_prompt_injection.py`.

#### 20. `https://github.com/NVIDIA-NeMo/Guardrails`
- **Commit inspected:** `7b101d4`
- **Licence:** Apache License 2.0
- **Actual functionality:** Programmable input/output guardrails for LLM applications.
- **Licensing restrictions:** None (Apache-2.0).
- **Integration plan:** Reference for input sanitisation, output schema validation, and tool-permission allowlisting.

---

### Additional Reference

#### 21. `https://github.com/Ethosbtc/sanctions-screening`
- **Commit inspected:** `df2fd2f`
- **Licence:** **UNCLEAR — No software `LICENSE` file** (`DATA_LICENSES.md` documents data terms only).
- **Actual functionality:** Python pipeline comparing UK Companies House Free Company Data Product against OpenSanctions, with precision/recall/false-positive evaluation (`evaluation/metrics.py`).
- **Licensing restrictions:** No software licence -> do not copy code. `DATA_LICENSES.md` confirms OpenSanctions is CC-BY-NC 4.0 and Companies House Free Company Data Product is OGL v3.0 (live companies only, dissolved absent).
- **Integration plan:** Use methodology insights only (never optimise recall without monitoring false-positive rate; account for dissolved companies).
