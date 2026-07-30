"""add encrypted integration provider configurations

Revision ID: 20260730_0023
Revises: 20260730_0022
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0023"
down_revision = "20260730_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_provider_configs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("client_id", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("client_secret", sa.String(length=2048), nullable=False, server_default=""),
        sa.Column("authorization_mode", sa.String(length=32), nullable=False, server_default="workspace_app"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "provider", name="uq_integration_provider_configs_workspace_provider"),
    )
    op.create_index("ix_integration_provider_configs_workspace_id", "integration_provider_configs", ["workspace_id"])
    op.create_index("ix_integration_provider_configs_provider", "integration_provider_configs", ["provider"])


def downgrade() -> None:
    op.drop_table("integration_provider_configs")
