# Evaluation & Benchmarks

Automated evaluation and regression tests live in `backend/tests/`:

- **`test_company_identification.py` & `test_evaluation_benchmarks.py`:** Validates UK company number normalisation, legal-form normalisation, disambiguation (never silently selecting among multiple candidates), and previous-name matching.
- **`test_ownership_and_resolution.py`:** Validates multi-level BODS v0.4 ownership chains, indirect economic interest calculation (`legal_control_proven=False`), circular ownership detection, overseas PSCs, super-secure PSCs, and person entity resolution (distinguishing namesakes by DOB).
- **`test_screening.py` & `test_evaluation_benchmarks.py`:** Measures precision, recall, and false-positive rate on labelled sanctions & PEP cases (verifying DOB mismatch suppression and absence of auto-confirmation).
- **`test_evidence_and_reporting.py`:** Validates immutable evidence hashing, tamper-evident audit chain detection, mechanical citation validation, and HTML/JSON/CSV report generation.
- **`test_security_and_injection.py`:** Validates prompt-injection resistance, forbidden tool blocking, SSRF protection, and untrusted-text wrapping.
- **`test_end_to_end_investigation.py`:** Validates the full workflow from `POST /api/v1/investigations` through `pending_review`, analyst `403` rejection, human reviewer confirmation, and report export.

## Limitations
- Benchmark datasets in `backend/tests/` use synthetic and public-record-shaped fixtures rather than live production scrapes, ensuring deterministic offline CI execution without redistributing restricted datasets.
- Live Companies House API verification requires a user-supplied `COMPANIES_HOUSE_API_KEY` in `.env`.
