"""Recursive ownership graph builder, UBO tracer, and indirect-interest calculator."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from itertools import pairwise
from typing import Any

import networkx as nx
from pydantic import BaseModel, Field

from app.connectors.identification import is_valid_uk_company_number, normalise_company_number
from app.ownership.bods import (
    BODSBundle,
    BODSEntityStatement,
    BODSPersonStatement,
    BODSRelationshipStatement,
    ShareBand,
    parse_natures_of_control,
    stable_id,
)


class OwnershipWarning(BaseModel):
    """Explicit warning about incomplete, circular, overseas, or exempt ownership."""

    code: str
    company_number: str
    message: str


class IndirectUBO(BaseModel):
    """Calculated indirect economic interest from root company to ultimate beneficial owner."""

    ubo_id: str
    ubo_name: str
    ubo_type: str  # person | overseas_entity | corporate_unfollowed
    path: list[str]
    indirect_economic_min_pct: float | None = None
    indirect_economic_max_pct: float | None = None
    is_indirect_calculation: bool = True
    legal_control_proven: bool = False
    note: str = (
        "Indirect economic interest is an arithmetic product of disclosed share bands and "
        "does not by itself prove legal control."
    )


class OwnershipGraphResult(BaseModel):
    """Complete ownership graph, BODS statements, UBOs, and warnings."""

    root_company_number: str
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)
    bods: BODSBundle = Field(default_factory=BODSBundle)
    indirect_ubos: list[IndirectUBO] = Field(default_factory=list)
    circular_paths: list[list[str]] = Field(default_factory=list)
    warnings: list[OwnershipWarning] = Field(default_factory=list)


BundleFetcher = Callable[[str], Awaitable[dict[str, Any]]]


async def build_ownership_graph(
    root_bundle: dict[str, Any],
    fetch_company_bundle: BundleFetcher | None = None,
    *,
    max_depth: int = 5,
    max_related_companies: int = 25,
) -> OwnershipGraphResult:
    """Build a BODS-compatible ownership graph with recursive UK corporate PSC traversal."""
    root_num = normalise_company_number(str(root_bundle.get("company_number") or ""))
    graph = nx.DiGraph()
    bods = BODSBundle()
    warnings: list[OwnershipWarning] = []
    seen_entities: set[str] = set()
    seen_persons: set[str] = set()
    visited_companies: set[str] = set()
    fetched_count = 0

    async def _visit_company(bundle: dict[str, Any], depth: int, lineage: set[str]) -> None:
        nonlocal fetched_count
        profile_wrap = bundle.get("profile") or {}
        profile = profile_wrap.get("data") if "data" in profile_wrap else profile_wrap
        comp_num = normalise_company_number(
            str(profile.get("company_number") or bundle.get("company_number") or "")
        )
        if not comp_num:
            return
        comp_name = str(profile.get("company_name") or comp_num)
        comp_url = str(profile_wrap.get("source_url") or f"https://api.company-information.service.gov.uk/company/{comp_num}")
        comp_ts = str(profile_wrap.get("fetched_at") or bundle.get("retrieved_at") or "")
        comp_node_id = f"company:{comp_num}"

        if comp_node_id not in seen_entities:
            seen_entities.add(comp_node_id)
            graph.add_node(
                comp_node_id,
                kind="company",
                label=comp_name,
                company_number=comp_num,
                status=profile.get("company_status", "unknown"),
                jurisdiction="GB",
                is_root=(comp_num == root_num),
            )
            bods.entities.append(
                BODSEntityStatement(
                    statement_id=stable_id("ent", comp_num),
                    name=comp_name,
                    company_number=comp_num,
                    status=str(profile.get("company_status", "unknown")),
                    source_url=comp_url,
                    retrieval_timestamp=comp_ts,
                )
            )

        if comp_num in visited_companies:
            return
        visited_companies.add(comp_num)

        pscs_wrap = bundle.get("pscs") or {}
        psc_items = pscs_wrap.get("items") or []
        psc_url = str(pscs_wrap.get("source_url") or f"{comp_url}/persons-with-significant-control")
        psc_ts = str(pscs_wrap.get("fetched_at") or comp_ts)

        psc_stmts_wrap = bundle.get("psc_statements") or {}
        for stmt_item in psc_stmts_wrap.get("items") or []:
            stmt_text = str(stmt_item.get("statement") or "")
            if stmt_text:
                # Normalise known Companies House live API spelling error ('signficant')
                display_stmt = stmt_text.replace("signficant", "significant")
                warnings.append(
                    OwnershipWarning(
                        code="psc_statement_present",
                        company_number=comp_num,
                        message=f"PSC statement on file: {display_stmt}",
                    )
                )

        exemptions_wrap = bundle.get("exemptions") or {}
        exemptions_data = (exemptions_wrap.get("data") or {}).get("exemptions") or {}
        has_psc_exemption = any(
            isinstance(v, dict)
            and any(not item.get("exempt_to") for item in (v.get("items") or []))
            for k, v in exemptions_data.items()
            if "psc_exempt" in str(k)
        )

        if not psc_items and profile.get("company_status") == "active":
            if has_psc_exemption:
                warnings.append(
                    OwnershipWarning(
                        code="psc_exempt_regulated_market",
                        company_number=comp_num,
                        message=(
                            f"Company {comp_num} is legally exempt from the PSC register "
                            "(voting shares traded on a regulated market)."
                        ),
                    )
                )
            else:
                warnings.append(
                    OwnershipWarning(
                        code="no_pscs_on_file",
                        company_number=comp_num,
                        message=f"No PSC records returned for active company {comp_num}.",
                    )
                )

        for psc in psc_items:
            if psc.get("ceased_on"):
                continue  # Keep active PSCs in primary ownership graph
            kind = str(psc.get("kind") or "")
            psc_name = str(psc.get("name") or "Unknown PSC")
            natures = list(psc.get("natures_of_control") or [])
            parsed_interests = parse_natures_of_control(natures)

            if "super-secure" in kind:
                warnings.append(
                    OwnershipWarning(
                        code="exempt_or_super_secure_psc",
                        company_number=comp_num,
                        message=f"Super-secure / protected PSC record for {comp_num}; identity withheld by law.",
                    )
                )
                continue

            if "individual-person-with-significant-control" in kind:
                dob = psc.get("date_of_birth") or {}
                pid = stable_id("person", psc_name.upper(), str(dob.get("year") or ""), str(dob.get("month") or ""))
                node_id = f"person:{pid}"
                if node_id not in seen_persons:
                    seen_persons.add(node_id)
                    graph.add_node(
                        node_id,
                        kind="person",
                        label=psc_name,
                        birth_year=dob.get("year"),
                        birth_month=dob.get("month"),
                        nationality=psc.get("nationality"),
                        country_of_residence=psc.get("country_of_residence"),
                    )
                    bods.persons.append(
                        BODSPersonStatement(
                            statement_id=pid,
                            full_name=psc_name,
                            birth_year=dob.get("year"),
                            birth_month=dob.get("month"),
                            nationality=psc.get("nationality"),
                            country_of_residence=psc.get("country_of_residence"),
                            source_url=psc_url,
                            retrieval_timestamp=psc_ts,
                        )
                    )
                _add_ownership_edges(
                    graph, bods, comp_node_id, node_id, psc_name, parsed_interests, natures, psc_url, psc_ts
                )

            elif "corporate-entity" in kind or "legal-person" in kind:
                ident = psc.get("identification") or {}
                reg_num_raw = str(ident.get("registration_number") or "")
                country_reg = str(ident.get("country_registered") or ident.get("place_registered") or "")
                is_uk = is_valid_uk_company_number(reg_num_raw) and (
                    not country_reg or "united kingdom" in country_reg.lower() or "england" in country_reg.lower() or "scotland" in country_reg.lower() or "wales" in country_reg.lower() or "northern ireland" in country_reg.lower() or "uk" == country_reg.lower()
                )
                child_num = normalise_company_number(reg_num_raw) if is_uk else reg_num_raw
                child_node_id = f"company:{child_num}" if is_uk else stable_id("overseas", psc_name.upper(), country_reg)

                if child_node_id not in seen_entities:
                    seen_entities.add(child_node_id)
                    graph.add_node(
                        child_node_id,
                        kind="company" if is_uk else "overseas_entity",
                        label=psc_name,
                        company_number=child_num,
                        jurisdiction=country_reg or ("GB" if is_uk else "UNKNOWN"),
                        is_overseas=not is_uk,
                    )
                    bods.entities.append(
                        BODSEntityStatement(
                            statement_id=stable_id("ent", child_node_id),
                            name=psc_name,
                            company_number=child_num,
                            jurisdiction=country_reg or ("GB" if is_uk else "UNKNOWN"),
                            is_overseas=not is_uk,
                            source_url=psc_url,
                            retrieval_timestamp=psc_ts,
                        )
                    )

                _add_ownership_edges(
                    graph, bods, comp_node_id, child_node_id, psc_name, parsed_interests, natures, psc_url, psc_ts
                )

                if not is_uk:
                    warnings.append(
                        OwnershipWarning(
                            code="overseas_corporate_psc",
                            company_number=comp_num,
                            message=f"Corporate PSC '{psc_name}' is registered outside UK ({country_reg or 'unspecified'}); chain cannot be traversed via Companies House.",
                        )
                    )
                elif child_num in lineage:
                    warnings.append(
                        OwnershipWarning(
                            code="circular_ownership_detected",
                            company_number=child_num,
                            message=f"Circular ownership detected involving {child_num}.",
                        )
                    )
                elif depth >= max_depth:
                    warnings.append(
                        OwnershipWarning(
                            code="max_depth_reached",
                            company_number=child_num,
                            message=f"Max traversal depth ({max_depth}) reached before resolving {child_num}.",
                        )
                    )
                elif fetched_count >= max_related_companies:
                    warnings.append(
                        OwnershipWarning(
                            code="related_companies_cap_reached",
                            company_number=child_num,
                            message=f"Related companies cap ({max_related_companies}) reached before {child_num}.",
                        )
                    )
                elif fetch_company_bundle is not None:
                    try:
                        fetched_count += 1
                        sub_bundle = await fetch_company_bundle(child_num)
                        await _visit_company(sub_bundle, depth + 1, lineage | {comp_num})
                    except Exception as exc:
                        warnings.append(
                            OwnershipWarning(
                                code="upstream_fetch_failed",
                                company_number=child_num,
                                message=f"Failed to fetch corporate PSC {child_num}: {exc}",
                            )
                        )

    await _visit_company(root_bundle, 1, {root_num})

    # Detect cycles
    cycles = [list(c) for c in nx.simple_cycles(graph)]
    indirect_ubos = _compute_indirect_ubos(graph, f"company:{root_num}")

    nodes = [{"id": n, **attrs} for n, attrs in graph.nodes(data=True)]
    edges = [
        {"source": u, "target": v, **attrs}
        for u, v, attrs in graph.edges(data=True)
    ]

    return OwnershipGraphResult(
        root_company_number=root_num,
        nodes=nodes,
        edges=edges,
        bods=bods,
        indirect_ubos=indirect_ubos,
        circular_paths=cycles,
        warnings=warnings,
    )


def _add_ownership_edges(
    graph: nx.DiGraph,
    bods: BODSBundle,
    subject_node_id: str,
    owner_node_id: str,
    owner_name: str,
    parsed_interests: list[tuple[str, ShareBand | None]],
    natures: list[str],
    source_url: str,
    retrieval_ts: str,
) -> None:
    """Add graph edge (subject -> owner) and BODS relationship statements."""
    econ_bands = [b for k, b in parsed_interests if k == "economic_ownership" and b is not None]
    primary_band = econ_bands[0] if econ_bands else None

    graph.add_edge(
        subject_node_id,
        owner_node_id,
        interest_kinds=[k for k, _ in parsed_interests],
        share_min=primary_band.minimum if primary_band else None,
        share_max=primary_band.maximum if primary_band else None,
        natures_of_control=natures,
        source_url=source_url,
        retrieval_timestamp=retrieval_ts,
    )

    for kind, band in parsed_interests:
        bods.relationships.append(
            BODSRelationshipStatement(
                statement_id=stable_id("rel", subject_node_id, owner_node_id, kind),
                subject_id=subject_node_id,
                interested_party_id=owner_node_id,
                interested_party_name=owner_name,
                interest_kind=kind,  # type: ignore[arg-type]
                share_band=band,
                natures_of_control=natures,
                source_url=source_url,
                retrieval_timestamp=retrieval_ts,
            )
        )


def _compute_indirect_ubos(graph: nx.DiGraph, root_id: str) -> list[IndirectUBO]:
    """Traverse simple paths from root company to leaf owners and compute indirect economic bands."""
    if root_id not in graph:
        return []

    results: list[IndirectUBO] = []
    leaf_nodes = [
        n for n, attrs in graph.nodes(data=True)
        if n != root_id and (graph.out_degree(n) == 0 or attrs.get("kind") in ("person", "overseas_entity"))
    ]

    for target in leaf_nodes:
        target_attrs = graph.nodes[target]
        for path in nx.all_simple_paths(graph, source=root_id, target=target):
            min_prod = 1.0
            max_prod = 1.0
            has_all_bands = True
            for u, v in pairwise(path):
                edge = graph[u][v]
                smin = edge.get("share_min")
                smax = edge.get("share_max")
                if smin is None or smax is None:
                    has_all_bands = False
                    break
                min_prod *= float(smin) / 100.0
                max_prod *= float(smax) / 100.0

            results.append(
                IndirectUBO(
                    ubo_id=target,
                    ubo_name=str(target_attrs.get("label") or target),
                    ubo_type=str(target_attrs.get("kind") or "unknown"),
                    path=list(path),
                    indirect_economic_min_pct=round(min_prod * 100.0, 2) if has_all_bands else None,
                    indirect_economic_max_pct=round(max_prod * 100.0, 2) if has_all_bands else None,
                    is_indirect_calculation=len(path) > 2,
                    legal_control_proven=False,
                )
            )
    return results
