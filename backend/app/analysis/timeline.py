"""Chronological Companies House filing timeline and ECCTA identity verification summary.

Adapts filing classification from StephenAbbott/opencheck (MIT).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

_PSC_TYPES = frozenset({"PSC01", "PSC02", "PSC03", "PSC04", "PSC05", "PSC06", "PSC07", "PSC08", "PSC09"})
_OFFICER_TYPES = frozenset({"AP01", "AP02", "AP03", "AP04", "TM01", "TM02", "CH01", "CH02", "288A", "288B", "288C"})
_ACCOUNTS_TYPES = frozenset({"AA", "AAMD", "AA01"})
_ADDRESS_TYPES = frozenset({"AD01", "AD02"})


class TimelineEvent(BaseModel):
    """A single chronological corporate event."""

    date: str
    event_category: str  # incorporation | ownership_change | officer_change | accounts | confirmation_statement | address_change | other
    filing_type: str
    description: str
    transaction_id: str = ""


def build_filing_timeline(filings: list[dict[str, Any]]) -> list[TimelineEvent]:
    """Classify and sort Companies House filings into a chronological corporate timeline."""
    events: list[TimelineEvent] = []
    for f in filings:
        ftype = str(f.get("type") or "").upper().strip()
        fdate = str(f.get("date") or "")
        desc = str(f.get("description") or ftype)
        tx_id = str(f.get("transaction_id") or "")

        if ftype in ("IN01", "NEWINC"):
            cat = "incorporation"
        elif ftype in _PSC_TYPES:
            cat = "ownership_change"
        elif ftype in _OFFICER_TYPES:
            cat = "officer_change"
        elif ftype in _ACCOUNTS_TYPES:
            cat = "accounts"
        elif ftype in ("CS01", "AR01"):
            cat = "confirmation_statement"
        elif ftype in _ADDRESS_TYPES:
            cat = "address_change"
        else:
            cat = "other"

        events.append(
            TimelineEvent(
                date=fdate,
                event_category=cat,
                filing_type=ftype,
                description=desc,
                transaction_id=tx_id,
            )
        )

    events.sort(key=lambda e: e.date, reverse=True)
    return events


def extract_eccta_identity_verification(
    officers: list[dict[str, Any]],
    pscs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarise UK ECCTA identity_verification_details for officers and PSCs."""
    verified = 0
    overdue = 0
    unverified_or_absent = 0
    details: list[dict[str, Any]] = []

    for kind, items in (("officer", officers), ("psc", pscs)):
        for item in items:
            idv = item.get("identity_verification_details")
            name = str(item.get("name") or "")
            if not idv or not isinstance(idv, dict):
                unverified_or_absent += 1
                continue
            status = str(idv.get("status") or "").lower()
            has_start = bool(idv.get("appointment_verification_start_on"))
            has_verified_on = bool(idv.get("identity_verified_on"))
            end_on = str(idv.get("appointment_verification_statement_end_on") or "")
            active_end = not end_on or end_on == "9999-12-31"
            if not status:
                if has_start and active_end:
                    status = "verified"
                else:
                    status = "pending"
            route = "acsp" if has_verified_on else ("gov_uk_one_login" if has_start else "unverified")
            if status == "verified":
                verified += 1
            elif status == "overdue":
                overdue += 1
            else:
                unverified_or_absent += 1
            details.append(
                {
                    "role_kind": kind,
                    "name": name,
                    "status": status,
                    "verification_route": route,
                    "verified_on": idv.get("identity_verified_on") or idv.get("appointment_verification_start_on"),
                    "due_on": idv.get("appointment_verification_statement_due_on"),
                }
            )

    return {
        "verified_count": verified,
        "overdue_count": overdue,
        "unverified_or_absent_count": unverified_or_absent,
        "records": details,
    }
