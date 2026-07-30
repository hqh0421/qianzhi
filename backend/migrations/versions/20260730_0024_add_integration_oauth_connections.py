"""add OAuth state, connection, and encrypted credential records

Revision ID: 20260730_0024
Revises: 20260730_0023
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0024"
down_revision = "20260730_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_oauth_states",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False, server_default="Gmail"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_hash"),
    )
    op.create_index("ix_integration_oauth_states_workspace_id", "integration_oauth_states", ["workspace_id"])
    op.create_index("ix_integration_oauth_states_user_id", "integration_oauth_states", ["user_id"])
    op.create_index("ix_integration_oauth_states_state_hash", "integration_oauth_states", ["state_hash"])
    op.create_index("ix_integration_oauth_states_provider_expires", "integration_oauth_states", ["provider", "expires_at"])

    op.create_table(
        "integration_connections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("installation_id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("auth_mode", sa.String(length=32), nullable=False, server_default="user_oauth"),
        sa.Column("display_name", sa.String(length=120), nullable=False, server_default="Gmail"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("granted_scopes", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["installation_id"], ["integration_installations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_integration_connections_workspace_id", "integration_connections", ["workspace_id"])
    op.create_index("ix_integration_connections_installation_id", "integration_connections", ["installation_id"])
    op.create_index("ix_integration_connections_owner_user_id", "integration_connections", ["owner_user_id"])
    op.create_index("ix_integration_connections_provider", "integration_connections", ["provider"])
    op.create_index("ix_integration_connections_workspace_provider_owner", "integration_connections", ["workspace_id", "provider", "owner_user_id"])

    op.create_table(
        "integration_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("secret_payload", sa.String(length=8192), nullable=False),
        sa.Column("refresh_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["connection_id"], ["integration_connections.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connection_id", name="uq_integration_credentials_connection"),
    )
    op.create_index("ix_integration_credentials_connection_id", "integration_credentials", ["connection_id"])


def downgrade() -> None:
    op.drop_table("integration_credentials")
    op.drop_table("integration_connections")
    op.drop_table("integration_oauth_states")
