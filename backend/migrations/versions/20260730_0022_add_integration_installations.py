"""add workspace integration installation records

Revision ID: 20260730_0022
Revises: 20260727_0021
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0022"
down_revision = "20260727_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_installations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("plugin_id", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="configuration_required"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("installed_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["installed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "plugin_id", name="uq_integration_installations_workspace_plugin"),
    )
    op.create_index("ix_integration_installations_workspace_id", "integration_installations", ["workspace_id"])
    op.create_index("ix_integration_installations_plugin_id", "integration_installations", ["plugin_id"])
    op.create_index(
        "ix_integration_installations_workspace_status",
        "integration_installations",
        ["workspace_id", "status"],
    )
    op.create_index("ix_integration_installations_installed_by", "integration_installations", ["installed_by"])


def downgrade() -> None:
    op.drop_table("integration_installations")
