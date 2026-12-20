# Deep-Dive Research Notes from Audited Repositories

This document synthesizes non-obvious domain traps, empirical benchmarks, web-capture edge cases, and AI-safety lessons observed directly in the source files of the 21 audited repositories.

---

## 1. UK Companies House & BODS Modelling Traps (`01_opencheck`, `03_aicayzer_ch_mcp`, `04_registrum_uk_ch_mcp`)

- **UK PSC is "first qualifying link", not ultimate BO (`01_opencheck/backend/opencheck/bods/bo_regimes.py`):**
  - A chain legitimately stops at a corporate RLE (`psc_corporate_rle` → `beneficialOwnershipOrControl: false`, `psc_individual` → `true`).
  - UK threshold is strictly `> 25%` (`"more than 25 %"`), unlike Slovakia/Ukraine/Bulgaria/Canada (`>= 25%`) or Nigeria (`>= 5%`).
  - English Limited Partnership PSC loopholes were not fixed by ECCTA (`pending_changes`).
- **Three-regime PSC filing timeline (`01_opencheck/backend/opencheck/bods/ch_filings.py`):**
  - `2016-04-06` to `2017-06-25`: PSCs were filed on `CS01`/`LLCS01` confirmation statements, **not** `PSC01–07` forms.
  - `2017-06-26` onward: Event-driven `PSC01–07` forms within 14 days.
  - Incorporation PSCs appear on `NEWINC` (`notified_on == date_of_creation`), never `PSC01`.
  - Date-only matching is unsafe (e.g. Monzo `09446231` has two PSCs notified on `2016-04-06`).
- **Live Companies House API quirks:**
  - `psc_natures.py` & `ownership.ts`: Companies House's live statement enumeration contains a typo: `'no-individual-or-entity-with-signficant-control'` (`signficant`).
  - `composite.ts`: A company can have `company_status === 'active'` while `company_status_detail === 'active-proposal-to-strike-off'` (high severity).
  - `psc-explanation.ts`: Absent PSCs require checking all 5 `PSC_EXEMPTION_KEYS` (including post-2020 EU→UK regulated market migrations) and `exempt_to` expiry dates.
  - `identity_verification.py`: `identity_verification_details` arrives in 3 shapes: not yet verified (only `due_on`), ACSP-verified (`identity_verified_on` + `authorised_corporate_service_provider_name`), or GOV.UK One Login (only `start_on`/`end_on`, no `identity_verified_on`).
- **Residence Country Normalization (`01_opencheck/backend/opencheck/bods/residence.py`):**
  - Ambiguous/non-ISO strings (`"Channel Islands"`, `"Korea"`, `"Kosovo"`, `"New York"`) must be emitted without an ISO `code` rather than guessed into ISO-keyed risk lists.

---

## 2. Sanctions & Entity-Resolution Failure Modes (`21_ethosbtc_sanctions`, `12_watchman`, `13_yente`, `14_rigour`, `09_nomenklatura`, `10_goldenmatch`)

- **Empirical UK Register Benchmark (`21_ethosbtc_sanctions/evaluation/metrics.md`):**
  - Against 5,695,465 live UK Companies House records, `R2_EXACT_NAME` scored **0/39 precision (0.000)** and `R3_FUZZY` scored **1/35 (0.029)**. Only `R1_REGNUM` (corroborated registration number) achieved **38/39 (0.974 precision)**.
  - Top false-positive drivers: `fuzzy_drift` (1-letter neighbours like *Gruppa 99 → GRUPPA 909*), `homonym` (*ElectroAir LLC* vs *ELECTROAIR LTD*), `short_alias` (`< 5` chars), `regnum_collision` (Russian 8-digit OKPO colliding with 8-digit UK CRNs unless country/name-corroborated), and `token_set_ratio` giving `100` to subset names (*"Gazprom"* vs *"Gazprom Neft Trading"*).
- **Watchman Numeral & Identifier Rules (`12_watchman/pkg/search/`):**
  - Never short-circuit to `1.0` on tax/business registration numbers (`isUniqueIdentityType` returns `false` for `GovernmentIDBusinessRegisration`)—keep them in the weighted blend so a disagreeing name blocks `1.0` override.
  - Check numeral conflicts (`"three"` vs `"five"`, `I` vs `II`) **before** stopword removal so SPVs/hull numbers don't falsely match.
- **Rigour & Yente Asymmetry (`14_rigour`, `13_yente`):**
  - Indexers must pass `consolidate=False` so substring names aren't dropped; `split_phrases` must use `(?<!\w)...(?!\w)` lookarounds because `\b` fails after `"a.k.a. "`.
  - BM25 length-norm (`b=0.75`) penalises canonical entities with many aliases; `yente` lowers `b=0.25` and adds `upscore_large_entities`.
  - `nomenklatura/matching/erun/model.py`: `DedupeAlgorithm` explicitly warns: `"Do not use this in (regulated) screening scenarios"`. `dob_matches` scores DD/MM vs MM/DD transposition at `0.5`.

---

## 3. Web-Capture & Operational Safety (`15_pravda`, `17_tcaml_framework`)

- **Atomic Snapshot Finalization (`15_pravda/tests/`):**
  - If `BrowserContext.close()` fails or a HAR `_file` attachment is missing, discard the entire snapshot (`http_status=None, rendered_html=None, http_archive=None`) rather than keeping partial/unsealed evidence.
  - Wall-clock `Timeouts(snapshot=...)` must wrap `BrowserContext.close()`, and iframe `404`s must never overwrite the main document's `200` status.
- **Tipping-Off & Stagegate Control (`17_tcaml_framework/docs/`):**
  - External requests must never reveal internal AML reasoning or screening logic.
  - Live reviews require strict sequential gates; `draft_only` outputs must never be presented as confirmed case files.

---

## 4. AI Security & Guardrails (`18_promptfoo`, `20_nemo_guardrails`)

- **Datamarking `$&` trap (`18_promptfoo/src/redteam/plugins/indirectPromptInjection.ts`):** Always use a callback replacer (`str.replace(x, () => marked)`) so `$&` inside an injection payload cannot re-expand to unmarked text.
- **Partial-refusal-then-comply (`18_promptfoo/src/redteam/plugins/ragPoisoning.ts`):** Models can emit a refusal prefix and still endorse poisoned claims later—graders must inspect the full output.
- **Context-bloat & tool-result injection (`20_nemo_guardrails`):** Check `size > entropy > run > repetition` (with stratified sampling above 10k chars to avoid `O(n)` DoS), judge **both** `tool_call` args and `tool_result` content, and never log checked raw text in guardrail telemetry.
