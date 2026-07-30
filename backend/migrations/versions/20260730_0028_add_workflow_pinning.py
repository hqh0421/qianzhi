"""add workflow pinning

Revision ID: 20260730_0028
Revises: 20260730_0027
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0028"
down_revision = "20260730_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "workflows",
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_workflows_pinned_at",
        "workflows",
        ["pinned_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_workflows_pinned_at", table_name="workflows")
    op.drop_column("workflows", "pinned_at")
