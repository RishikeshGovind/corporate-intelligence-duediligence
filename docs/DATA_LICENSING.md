# Data Licensing & Commercial Readiness

This document separates **data licensing** from **software licensing**. An MIT or Apache-2.0 software licence on a repository never grants commercial rights to the underlying datasets.

---

## 1. Configured Data Sources Registry

| Source Name | Jurisdiction | Data Type | Official URL | Update Frequency | Licence | Commercial Usage Status | Fallback Behaviour |
|---|---|---|---|---|---|---|---|
| **UK Companies House REST API** | UK | Company profiles, officers, PSCs, filings, charges, insolvency | `https://api.company-information.service.gov.uk` | Real-time | Open Government Licence v3.0 (OGL v3.0) & Crown Copyright | **Permitted** (subject to API terms & attribution) | Fails explicitly if API key missing (no silent fallback) |
| **UK Companies House Free Company Data Product** | UK | Bulk basic company snapshot (live companies only) | `https://download.companieshouse.gov.uk/en_output.html` | Monthly | OGL v3.0 | **Permitted** (with attribution; note dissolved companies absent) | Optional bulk supplement |
| **UK Sanctions List (FCDO)** | UK | Designated persons & entities under UK Sanctions | `https://www.gov.uk/government/publications/the-uk-sanctions-list` | As updated by FCDO | OGL v3.0 | **Permitted** (with Crown Copyright attribution) | Built-in official connector |
| **UN Security Council Consolidated List** | International | UN Sanctions List (XML) | `https://scsanctions.un.org/resources/xml/en/consolidated.xml` | As updated by UNSC | UN Public Data Terms (non-exclusive public access, attribution required) | **Permitted** (verify UN terms for redistribution) | Built-in official connector |
| **OFAC SDN List** | US | Specially Designated Nationals & Blocked Persons | `https://www.treasury.gov/ofac/downloads/sdn.csv` | As updated by US Treasury | US Government Public Domain (17 U.S.C. § 105) | **Permitted** | Built-in official connector |
| **EU Consolidated Financial Sanctions** | EU | EU Financial Sanctions Files | `https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions` | As updated by EC | European Commission Reuse Decision (2011/833/EU) | **Permitted** (with attribution; note EU Login/token may be required for automated download) | Configurable connector |
| **OpenSanctions (Consolidated)** | Global | Consolidated Sanctions & PEPs | `https://www.opensanctions.org/datasets/sanctions/` | Daily | **CC-BY-NC 4.0** (Non-Commercial) | **RESTRICTED — NOT PERMITTED for commercial use without paid licence** | **NEVER silently enabled or fallen back to** |

---

## 2. Commercial Rules Enforced in Code

1. **No Silent Non-Commercial Fallback:** The application never downloads or falls back to `CC-BY-NC 4.0` datasets (such as OpenSanctions) in default or commercial configurations.
2. **Explicit Connector Registry:** Every data source is registered in `DataSourceRegistry` with `licence`, `commercial_status`, `last_retrieved_at`, `dataset_version`, and `health_status`.
3. **PEP Screening Boundary:** Because comprehensive global PEP lists are typically commercial or non-commercial (e.g. OpenSanctions PEPs under CC-BY-NC), the platform provides:
   - A pluggable PEP connector interface supporting licensed/commercial PEP feeds or user-supplied lawful datasets.
   - Publicly available UK/official parliamentary/public-office datasets where lawfully licensed, clearly labelled with coverage limitations.
4. **UK GDPR & Data Minimisation:**
   - Only public-register and official-list data is processed.
   - Configurable data retention and deletion policies (`RETENTION_DAYS`) for investigation caches and personal data extracts.
   - Every report includes a disclaimer that it is an investigative aid and not a legal determination or automated compliance decision (satisfying UK GDPR Article 22 human-in-the-loop requirements).
