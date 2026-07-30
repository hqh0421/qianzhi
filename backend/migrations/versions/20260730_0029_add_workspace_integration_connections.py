"""allow workspace-owned integration connections and action bindings

Revision ID: 20260730_0029
Revises: 20260730_0028
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0029"
down_revision = "20260730_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "integration_connections",
        "owner_user_id",
        existing_type=sa.String(length=36),
        nullable=True,
    )
    op.alter_column(
        "integration_action_bindings",
        "owner_user_id",
        existing_type=sa.String(length=36),
        nullable=True,
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM integration_connections WHERE owner_user_id IS NULL"))
    op.alter_column(
        "integration_action_bindings",
        "owner_user_id",
        existing_type=sa.String(length=36),
        nullable=False,
    )
    op.alter_column(
        "integration_connections",
        "owner_user_id",
        existing_type=sa.String(length=36),
        nullable=False,
    )
