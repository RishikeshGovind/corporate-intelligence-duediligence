"""Add sanctions_records table.

Revision ID: 0003_add_sanctions_records
Revises: 0002_add_gates_json
Create Date: 2026-12-20
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_add_sanctions_records"
down_revision = "0002_add_gates_json"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sanctions_records",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("source_list", sa.String(128), index=True, nullable=False),
        sa.Column("source_record_id", sa.String(128), index=True, nullable=False),
        sa.Column("entity_type", sa.String(32), index=True, nullable=False),
        sa.Column("primary_name", sa.String(512), index=True, nullable=False),
        sa.Column("aliases_json", sa.JSON, nullable=False),
        sa.Column("dates_of_birth_json", sa.JSON, nullable=False),
        sa.Column("nationalities_json", sa.JSON, nullable=False),
        sa.Column("identifiers_json", sa.JSON, nullable=False),
        sa.Column("program", sa.String(255), nullable=False, server_default=""),
        sa.Column("dataset_version", sa.String(128), nullable=False, server_default=""),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("sanctions_records")
