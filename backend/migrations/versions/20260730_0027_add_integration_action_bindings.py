"""add explicit integration action bindings

Revision ID: 20260730_0027
Revises: 20260730_0026
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0027"
down_revision = "20260730_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_action_bindings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("action_id", sa.String(length=96), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("exposed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("approval_mode", sa.String(length=32), nullable=False, server_default="not_required"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["connection_id"], ["integration_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connection_id", "action_id", name="uq_integration_action_bindings_connection_action"),
    )
    op.create_index("ix_integration_action_bindings_workspace_id", "integration_action_bindings", ["workspace_id"])
    op.create_index("ix_integration_action_bindings_connection_id", "integration_action_bindings", ["connection_id"])
    op.create_index("ix_integration_action_bindings_owner_user_id", "integration_action_bindings", ["owner_user_id"])
    op.create_index("ix_integration_action_bindings_workspace_owner", "integration_action_bindings", ["workspace_id", "owner_user_id"])


def downgrade() -> None:
    op.drop_table("integration_action_bindings")
