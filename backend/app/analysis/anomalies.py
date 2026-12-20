"""Deterministic UK corporate red-flag & anomaly detector."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AnomalySignal(BaseModel):
    """Explainable corporate anomaly requiring human context."""

    code: str
    severity: str  # low | medium | high
    title: str
    description: str
    affected_entities: list[str] = Field(default_factory=list)
    requires_human_context: bool = True


def detect_corporate_anomalies(
    *,
    company_number: str,
    profile: dict[str, Any],
    filings: list[dict[str, Any]],
    connected_companies: list[dict[str, Any]],
    eccta_summary: dict[str, Any],
) -> list[AnomalySignal]:
    """Detect deterministic UK corporate anomalies from Companies House records."""
    signals: list[AnomalySignal] = []

    # 0. Active company with active-proposal-to-strike-off detail
    status_detail = str(profile.get("company_status_detail") or "").lower()
    if status_detail and "strike-off" in status_detail:
        signals.append(
            AnomalySignal(
                code="active_proposal_to_strike_off",
                severity="high",
                title=f"Company status detail: {status_detail}",
                description=(
                    "Company is marked 'active' on Companies House while "
                    f"company_status_detail is '{status_detail}'."
                ),
                affected_entities=[company_number],
            )
        )

    # 1. Address churn (>= 3 AD01 filings)
    ad01_count = sum(1 for f in filings if str(f.get("type") or "").upper() == "AD01")
    if ad01_count >= 3:
        signals.append(
            AnomalySignal(
                code="address_churn",
                severity="medium",
                title=f"Registered office changed {ad01_count} times (AD01)",
                description=f"{ad01_count} AD01 change-of-registered-office filings recorded.",
                affected_entities=[company_number],
            )
        )

    # 2. Strike-off / Gazette notices (GAZ1 / DISS40)
    strike_offs = [
        f for f in filings if str(f.get("type") or "").upper() in ("GAZ1", "DISS40", "GAZ2")
    ]
    if strike_offs:
        signals.append(
            AnomalySignal(
                code="strike_off_notice",
                severity="high",
                title=f"{len(strike_offs)} Gazette / strike-off notice(s) on file",
                description="Compulsory or voluntary strike-off notice(s) (GAZ1/GAZ2/DISS40) recorded.",
                affected_entities=[company_number],
            )
        )

    # 3. Mass director resignations (>= 2 TM01 filings)
    tm01_count = sum(1 for f in filings if str(f.get("type") or "").upper() == "TM01")
    if tm01_count >= 2:
        signals.append(
            AnomalySignal(
                code="multiple_director_terminations",
                severity="medium",
                title=f"{tm01_count} director termination filings (TM01)",
                description=f"{tm01_count} TM01 officer termination filings recorded.",
                affected_entities=[company_number],
            )
        )

    # 4. ECCTA identity verification overdue
    overdue_idv = int(eccta_summary.get("overdue_count") or 0)
    if overdue_idv > 0:
        signals.append(
            AnomalySignal(
                code="eccta_verification_overdue",
                severity="high",
                title=f"{overdue_idv} officer/PSC ECCTA identity verification(s) overdue",
                description="Companies House record indicates overdue ECCTA identity verification.",
                affected_entities=[company_number],
            )
        )

    # 5. Potential phoenixing (connected dissolved/liquidated companies)
    dissolved = [
        str(c.get("company_number"))
        for c in connected_companies
        if str(c.get("company_status") or "").lower() in ("dissolved", "liquidation", "receivership")
    ]
    if len(dissolved) >= 2:
        signals.append(
            AnomalySignal(
                code="serial_dissolved_connections",
                severity="medium",
                title=f"Officers linked to {len(dissolved)} dissolved/insolvent companies",
                description=(
                    f"Connected company numbers {', '.join(dissolved[:5])} are dissolved or in liquidation. "
                    "Review context to distinguish normal business exits from phoenixing."
                ),
                affected_entities=dissolved,
            )
        )

    return signals
