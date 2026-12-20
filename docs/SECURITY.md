# Security & Prompt Injection Controls

All external content (Companies House filings, PDFs, HTML pages, API responses, third-party datasets) is treated as **untrusted data**.

## Implemented Controls (`backend/app/agent/tools.py`, `backend/app/evidence/store.py`)

1. **Data/Instruction Separation:** Untrusted text is stripped of control characters and wrapped in `<UNTRUSTED_DOCUMENT_DATA>...</UNTRUSTED_DOCUMENT_DATA>` delimiters; known injection phrases are flagged in `injection_signals_detected`.
2. **Mechanical Citation Validation:** Even if an LLM is compromised by prompt injection, `validate_claims_against_evidence()` drops any claim lacking valid `evidence_ids` and withholds the executive summary on violation.
3. **Strict Tool Allowlist:** Only read-only investigative tools (`ALLOWED_INVESTIGATION_TOOLS`) are permitted. Action tools (`approve_entity`, `reject_entity`, `modify_reviewer_decision`, `execute_shell`, `send_email`, `make_payment`) raise `ToolPermissionError`.
4. **Role-Based Human Review Gate:** `POST /api/v1/investigations/{id}/findings/{finding_id}/review` requires `X-API-Token` with the `reviewer` role (`require_reviewer`). Analysts and AI agents receive HTTP `403 Forbidden`.
5. **SSRF Protection:** `validate_safe_public_url()` blocks non-HTTP(S) schemes, loopback (`127.0.0.1`, `localhost`), link-local (`169.254.169.254`), and private RFC1918 IP ranges.
6. **Safe PDF Parsing:** `extract_safe_pdf_text()` enforces byte-size (`10 MB`) and page-count (`25 pages`) limits.
7. **Tamper-Evident Audit Trail:** `AuditEvent` rows are SHA-256 hash-chained (`prev_hash` -> `event_hash`) and verifiable via `verify_audit_chain()`.
