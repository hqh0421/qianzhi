"""add conversation pinning

Revision ID: 20260730_0026
Revises: 20260730_0025
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0026"
down_revision = "20260730_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_conversations_pinned_at",
        "conversations",
        ["pinned_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_conversations_pinned_at", table_name="conversations")
    op.drop_column("conversations", "pinned_at")
