"""Add gates_json to investigations.

Revision ID: 0002_add_gates_json
Revises: 0001_initial
Create Date: 2026-12-20
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_add_gates_json"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("investigations", sa.Column("gates_json", sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column("investigations", "gates_json")
