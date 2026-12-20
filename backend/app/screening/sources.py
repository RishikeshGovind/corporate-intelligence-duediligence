"""Data-source registry and official public sanctions list parsers (UK, UN, OFAC, EU)."""

from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class DataSourceMetadata(BaseModel):
    """Metadata and commercial-readiness record for a configured data source."""

    source_id: str
    name: str
    url: str
    jurisdiction: str
    data_type: str
    update_frequency: str
    licence: str
    commercial_status: Literal["permitted", "restricted_non_commercial", "credentials_required"]
    last_successful_retrieval: str | None = None
    dataset_version: str | None = None
    health_status: str = "configured"


OFFICIAL_DATA_SOURCES: list[DataSourceMetadata] = [
    DataSourceMetadata(
        source_id="uk_companies_house",
        name="UK Companies House REST API",
        url="https://api.company-information.service.gov.uk",
        jurisdiction="UK",
        data_type="Company profiles, officers, PSCs, filings, charges, insolvency",
        update_frequency="Real-time",
        licence="Open Government Licence v3.0 (OGL v3.0)",
        commercial_status="permitted",
    ),
    DataSourceMetadata(
        source_id="uk_sanctions_list",
        name="UK Sanctions List (FCDO)",
        url="https://www.gov.uk/government/publications/the-uk-sanctions-list",
        jurisdiction="UK",
        data_type="Sanctions designations",
        update_frequency="As updated by FCDO",
        licence="Open Government Licence v3.0 (OGL v3.0)",
        commercial_status="permitted",
    ),
    DataSourceMetadata(
        source_id="un_consolidated_list",
        name="UN Security Council Consolidated List",
        url="https://scsanctions.un.org/resources/xml/en/consolidated.xml",
        jurisdiction="International",
        data_type="Sanctions designations",
        update_frequency="As updated by UNSC",
        licence="UN Public Data Terms (attribution required)",
        commercial_status="permitted",
    ),
    DataSourceMetadata(
        source_id="ofac_sdn",
        name="US OFAC Specially Designated Nationals (SDN)",
        url="https://www.treasury.gov/ofac/downloads/sdn.csv",
        jurisdiction="US",
        data_type="Sanctions designations",
        update_frequency="As updated by US Treasury",
        licence="US Government Public Domain (17 U.S.C. § 105)",
        commercial_status="permitted",
    ),
    DataSourceMetadata(
        source_id="eu_financial_sanctions",
        name="EU Consolidated Financial Sanctions",
        url="https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions",
        jurisdiction="EU",
        data_type="Sanctions designations",
        update_frequency="As updated by European Commission",
        licence="European Commission Reuse Decision (2011/833/EU)",
        commercial_status="permitted",
    ),
    DataSourceMetadata(
        source_id="opensanctions_consolidated",
        name="OpenSanctions Consolidated (Disabled by Default)",
        url="https://www.opensanctions.org/datasets/sanctions/",
        jurisdiction="Global",
        data_type="Sanctions & PEPs",
        update_frequency="Daily",
        licence="CC-BY-NC 4.0 (Non-Commercial)",
        commercial_status="restricted_non_commercial",
        health_status="disabled_commercial_policy",
    ),
]


class SanctionsRecord(BaseModel):
    """Normalised sanctions target record from an official public list."""

    source_list: str
    source_record_id: str
    entity_type: Literal["individual", "entity"]
    primary_name: str
    aliases: list[str] = Field(default_factory=list)
    dates_of_birth: list[str] = Field(default_factory=list)
    nationalities: list[str] = Field(default_factory=list)
    addresses: list[str] = Field(default_factory=list)
    identifiers: list[str] = Field(default_factory=list)
    program: str = ""
    dataset_version: str = ""
    retrieved_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


def parse_ofac_sdn_csv(csv_text: str, dataset_version: str = "ofac-sdn") -> list[SanctionsRecord]:
    """Parse official OFAC SDN CSV rows into normalised SanctionsRecord objects."""
    records: list[SanctionsRecord] = []
    reader = csv.reader(io.StringIO(csv_text))
    for row in reader:
        if len(row) < 4:
            continue
        ent_num = row[0].strip()
        name = row[1].strip()
        sdn_type = row[2].strip().lower()
        program = row[3].strip()
        remarks = row[11].strip() if len(row) > 11 else ""
        if not ent_num or ent_num == "-0-":
            continue
        records.append(
            SanctionsRecord(
                source_list="OFAC SDN",
                source_record_id=ent_num,
                entity_type="individual" if "individual" in sdn_type else "entity",
                primary_name=name,
                program=program,
                identifiers=[remarks] if "ID" in remarks else [],
                dataset_version=dataset_version,
            )
        )
    return records


def parse_un_consolidated_xml(xml_text: str, dataset_version: str = "un-xml") -> list[SanctionsRecord]:
    """Parse UN Security Council Consolidated XML into SanctionsRecord objects."""
    records: list[SanctionsRecord] = []
    root = ET.fromstring(xml_text)

    for ind in root.findall(".//INDIVIDUAL"):
        dataid = (ind.findtext("DATAID") or "").strip()
        parts = [
            (ind.findtext("FIRST_NAME") or "").strip(),
            (ind.findtext("SECOND_NAME") or "").strip(),
            (ind.findtext("THIRD_NAME") or "").strip(),
        ]
        primary = " ".join(p for p in parts if p)
        aliases = [
            (a.findtext("ALIAS_NAME") or "").strip()
            for a in ind.findall(".//INDIVIDUAL_ALIAS")
            if (a.findtext("ALIAS_NAME") or "").strip()
        ]
        dobs = [
            (d.findtext("DATE") or d.findtext("YEAR") or "").strip()
            for d in ind.findall(".//INDIVIDUAL_DATE_OF_BIRTH")
            if (d.findtext("DATE") or d.findtext("YEAR") or "").strip()
        ]
        nats = [
            (n.findtext("VALUE") or "").strip()
            for n in ind.findall(".//NATIONALITY")
            if (n.findtext("VALUE") or "").strip()
        ]
        if primary:
            records.append(
                SanctionsRecord(
                    source_list="UN Consolidated List",
                    source_record_id=dataid or primary,
                    entity_type="individual",
                    primary_name=primary,
                    aliases=aliases,
                    dates_of_birth=dobs,
                    nationalities=nats,
                    dataset_version=dataset_version,
                )
            )

    for ent in root.findall(".//ENTITY"):
        dataid = (ent.findtext("DATAID") or "").strip()
        primary = (ent.findtext("FIRST_NAME") or "").strip()
        aliases = [
            (a.findtext("ALIAS_NAME") or "").strip()
            for a in ent.findall(".//ENTITY_ALIAS")
            if (a.findtext("ALIAS_NAME") or "").strip()
        ]
        if primary:
            records.append(
                SanctionsRecord(
                    source_list="UN Consolidated List",
                    source_record_id=dataid or primary,
                    entity_type="entity",
                    primary_name=primary,
                    aliases=aliases,
                    dataset_version=dataset_version,
                )
            )
    return records


def parse_uk_sanctions_xml(xml_text: str, dataset_version: str = "uk-fcdo-xml") -> list[SanctionsRecord]:
    """Parse UK FCDO Sanctions List XML into SanctionsRecord objects."""
    records: list[SanctionsRecord] = []
    root = ET.fromstring(xml_text)

    for desig in root.findall(".//Designation"):
        uid = (desig.findtext("UniqueID") or desig.findtext("OFSIGroupID") or "").strip()
        kind_raw = (desig.findtext("IndividualEntityShip") or "Entity").strip().lower()
        entity_type: Literal["individual", "entity"] = (
            "individual" if "individual" in kind_raw else "entity"
        )
        regime = (desig.findtext("RegimeName") or "").strip()

        names: list[str] = []
        for n in desig.findall(".//Names/Name"):
            parts = [
                (n.findtext(tag) or "").strip()
                for tag in ("Name1", "Name2", "Name3", "Name4", "Name5", "Name6")
            ]
            full = " ".join(p for p in parts if p)
            if full:
                names.append(full)
        if not names:
            continue

        dobs = [
            (d.text or "").strip()
            for d in desig.findall(".//DOBs/DOB")
            if (d.text or "").strip()
        ]
        nats = [
            (nat.text or "").strip()
            for nat in desig.findall(".//Nationalities/Nationality")
            if (nat.text or "").strip()
        ]
        records.append(
            SanctionsRecord(
                source_list="UK Sanctions List",
                source_record_id=uid or names[0],
                entity_type=entity_type,
                primary_name=names[0],
                aliases=names[1:],
                dates_of_birth=dobs,
                nationalities=nats,
                program=regime,
                dataset_version=dataset_version,
            )
        )
    return records


def parse_eu_sanctions_xml(xml_text: str, dataset_version: str = "eu-fsf-xml") -> list[SanctionsRecord]:
    """Parse EU Consolidated Financial Sanctions XML into SanctionsRecord objects."""
    records: list[SanctionsRecord] = []
    root = ET.fromstring(xml_text)

    for ent in root.findall(".//{*}sanctionEntity"):
        logical_id = (ent.attrib.get("logicalId") or ent.attrib.get("euReferenceNumber") or "").strip()
        subj_el = ent.find("{*}subjectType")
        subj_code = (subj_el.attrib.get("code") if subj_el is not None else "enterprise") or "enterprise"
        entity_type: Literal["individual", "entity"] = (
            "individual" if subj_code.lower() == "person" else "entity"
        )

        names = [
            (na.attrib.get("wholeName") or "").strip()
            for na in ent.findall("{*}nameAlias")
            if (na.attrib.get("wholeName") or "").strip()
        ]
        if not names:
            continue

        dobs = [
            (bd.attrib.get("birthdate") or bd.attrib.get("year") or "").strip()
            for bd in ent.findall("{*}birthdate")
            if (bd.attrib.get("birthdate") or bd.attrib.get("year") or "").strip()
        ]
        nats = [
            (cz.attrib.get("countryIso2Code") or cz.attrib.get("countryDescription") or "").strip()
            for cz in ent.findall("{*}citizenship")
            if (cz.attrib.get("countryIso2Code") or cz.attrib.get("countryDescription") or "").strip()
        ]
        records.append(
            SanctionsRecord(
                source_list="EU Financial Sanctions",
                source_record_id=logical_id or names[0],
                entity_type=entity_type,
                primary_name=names[0],
                aliases=names[1:],
                dates_of_birth=dobs,
                nationalities=nats,
                dataset_version=dataset_version,
            )
        )
    return records
