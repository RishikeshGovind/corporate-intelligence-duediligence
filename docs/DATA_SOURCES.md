# Data Sources Registry

All data sources are registered in `backend/app/screening/sources.py` (`OFFICIAL_DATA_SOURCES`) and exposed via `GET /api/v1/data-sources`.

| Source ID | Name | Jurisdiction | Licence | Commercial Status |
|---|---|---|---|---|
| `uk_companies_house` | UK Companies House REST API | UK | OGL v3.0 | Permitted |
| `uk_sanctions_list` | UK Sanctions List (FCDO) | UK | OGL v3.0 | Permitted |
| `un_consolidated_list` | UN Security Council Consolidated List | International | UN Public Data Terms | Permitted |
| `ofac_sdn` | US OFAC SDN List | US | US Public Domain (17 U.S.C. § 105) | Permitted |
| `eu_financial_sanctions` | EU Consolidated Financial Sanctions | EU | EC Reuse Decision (2011/833/EU) | Permitted |
| `opensanctions_consolidated` | OpenSanctions Consolidated | Global | CC-BY-NC 4.0 | Restricted (Disabled by Default) |
