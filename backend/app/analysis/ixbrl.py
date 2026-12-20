"""XXE-safe UK Companies House iXBRL financial statement parser.

Adapts iXBRL tag mapping concepts from WillJK95/multitool (MIT) with strict
DOCTYPE/ENTITY rejection to prevent XML External Entity (XXE) attacks.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from app.analysis.financials import FinancialStatementsInput

_TAG_TO_FIELD: dict[str, str] = {
    "turnoverrevenue": "turnover",
    "turnover": "turnover",
    "grossprofitloss": "gross_profit",
    "operatingprofitloss": "operating_profit",
    "profitloss": "net_profit",
    "profitlossforperiod": "net_profit",
    "currentassets": "current_assets",
    "creditorsduewithinoneyear": "current_liabilities",
    "currentliabilities": "current_liabilities",
    "totalassetslesscurrentliabilities": "total_assets",
    "fixedassets": "total_assets",
    "netassetsliabilities": "shareholder_funds",
    "shareholdersfunds": "shareholder_funds",
    "equity": "shareholder_funds",
    "cashbankonhand": "cash",
    "cashatbankandinhand": "cash",
}


class UnsafeXMLError(ValueError):
    """Raised when an XML/iXBRL document contains DOCTYPE or ENTITY declarations."""


def _parse_numeric(raw_text: str, sign: str | None, scale: str | None) -> float | None:
    cleaned = re.sub(r"[,\s£$€]", "", (raw_text or "").strip())
    if not cleaned or cleaned in ("-", "—"):
        return None
    negative = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        negative = True
        cleaned = cleaned[1:-1]
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if sign == "-":
        val = -abs(val)
    if negative:
        val = -abs(val)
    if scale and scale.lstrip("-").isdigit():
        val *= 10 ** int(scale)
    return val


def parse_ixbrl_statements(
    ixbrl_text: str,
    *,
    source_document: str = "Companies House iXBRL Accounts",
) -> list[FinancialStatementsInput]:
    """Parse UK iXBRL financial facts into FinancialStatementsInput per reporting period."""
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", ixbrl_text, re.IGNORECASE):
        raise UnsafeXMLError("Rejected iXBRL document containing DOCTYPE or ENTITY declaration.")

    root = ET.fromstring(ixbrl_text)

    # Map context IDs to period end dates
    contexts: dict[str, str] = {}
    for ctx in root.findall(".//{*}context"):
        cid = ctx.attrib.get("id", "")
        instant = ctx.findtext(".//{*}instant")
        end_date = ctx.findtext(".//{*}endDate")
        period = (instant or end_date or "").strip()
        if cid and period:
            contexts[cid] = period

    by_period: dict[str, dict[str, Any]] = {}
    for elem in root.findall(".//{*}nonFraction"):
        name_attr = elem.attrib.get("name", "")
        local_name = name_attr.split(":")[-1].lower()
        field = _TAG_TO_FIELD.get(local_name)
        if not field:
            continue

        ctx_ref = elem.attrib.get("contextRef", "")
        period = contexts.get(ctx_ref, "unknown")
        val = _parse_numeric(
            "".join(elem.itertext()),
            elem.attrib.get("sign"),
            elem.attrib.get("scale"),
        )
        if val is None:
            continue

        bucket = by_period.setdefault(
            period,
            {"period_end": period, "source_document": source_document},
        )
        bucket.setdefault(field, val)

    return [FinancialStatementsInput(**data) for _, data in sorted(by_period.items(), reverse=True)]
