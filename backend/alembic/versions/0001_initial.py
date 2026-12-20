"""Initial database schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-20
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "investigations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("company_number", sa.String(16), index=True, nullable=False),
        sa.Column("company_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("status", sa.String(48), index=True, nullable=False, server_default="pending"),
        sa.Column("created_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("profile_json", sa.JSON, nullable=True),
        sa.Column("officers_json", sa.JSON, nullable=True),
        sa.Column("pscs_json", sa.JSON, nullable=True),
        sa.Column("ownership_json", sa.JSON, nullable=True),
        sa.Column("connected_entities_json", sa.JSON, nullable=True),
        sa.Column("filings_json", sa.JSON, nullable=True),
        sa.Column("charges_json", sa.JSON, nullable=True),
        sa.Column("insolvency_json", sa.JSON, nullable=True),
        sa.Column("financials_json", sa.JSON, nullable=True),
        sa.Column("screening_json", sa.JSON, nullable=True),
        sa.Column("adverse_json", sa.JSON, nullable=True),
        sa.Column("risk_indicators_json", sa.JSON, nullable=True),
        sa.Column("agent_brief_json", sa.JSON, nullable=True),
        sa.Column("unresolved_questions_json", sa.JSON, nullable=True),
    )
    op.create_table(
        "evidence_records",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False),
        sa.Column("subject_entity_id", sa.String(128), index=True, nullable=False),
        sa.Column("claim_type", sa.String(128), index=True, nullable=False),
        sa.Column("claim_value", sa.Text, nullable=False),
        sa.Column("source_organisation", sa.String(255), nullable=False),
        sa.Column("source_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("source_record_id", sa.String(255), nullable=False, server_default=""),
        sa.Column("retrieval_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("publication_date", sa.String(64), nullable=True),
        sa.Column("content_hash", sa.String(128), nullable=False, server_default=""),
        sa.Column("source_extract_json", sa.JSON, nullable=True),
        sa.Column("extraction_method", sa.String(64), nullable=False, server_default="direct_source"),
        sa.Column("verification_status", sa.String(48), nullable=False, server_default="unverified"),
        sa.Column("related_risk_indicators_json", sa.JSON, nullable=True),
    )
    op.create_table(
        "findings",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False),
        sa.Column("category", sa.String(64), index=True, nullable=False),
        sa.Column("severity", sa.String(32), nullable=False, server_default="medium"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("confidence", sa.String(32), nullable=False, server_default="medium"),
        sa.Column("source", sa.String(255), nullable=False),
        sa.Column("explanation", sa.Text, nullable=False, server_default=""),
        sa.Column("matching_attributes_json", sa.JSON, nullable=True),
        sa.Column("evidence_ids_json", sa.JSON, nullable=False),
        sa.Column("review_status", sa.String(48), index=True, nullable=False, server_default="pending_review"),
        sa.Column("reviewer_id", sa.String(128), nullable=True),
        sa.Column("reviewer_notes", sa.Text, nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False),
        sa.Column("finding_id", sa.String(64), index=True, nullable=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("actor_role", sa.String(48), nullable=False),
        sa.Column("previous_status", sa.String(48), nullable=True),
        sa.Column("new_status", sa.String(48), nullable=True),
        sa.Column("comments", sa.Text, nullable=False, server_default=""),
        sa.Column("evidence_ids_json", sa.JSON, nullable=False),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("event_hash", sa.String(64), index=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "api_cache",
        sa.Column("cache_key", sa.String(255), primary_key=True),
        sa.Column("namespace", sa.String(64), index=True, nullable=False),
        sa.Column("payload_json", sa.JSON, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), index=True, nullable=False),
    )
    op.create_table(
        "data_sources",
        sa.Column("source_id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("jurisdiction", sa.String(64), nullable=False),
        sa.Column("data_type", sa.String(128), nullable=False),
        sa.Column("update_frequency", sa.String(64), nullable=False),
        sa.Column("licence", sa.String(255), nullable=False),
        sa.Column("commercial_status", sa.String(64), nullable=False),
        sa.Column("last_successful_retrieval", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dataset_version", sa.String(128), nullable=True),
        sa.Column("health_status", sa.String(32), nullable=False, server_default="configured"),
    )


def downgrade() -> None:
    op.drop_table("data_sources")
    op.drop_table("api_cache")
    op.drop_table("audit_events")
    op.drop_table("findings")
    op.drop_table("evidence_records")
    op.drop_table("investigations")
