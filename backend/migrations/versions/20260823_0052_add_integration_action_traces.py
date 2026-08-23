"""add searchable integration action traces

Revision ID: 20260823_0052
Revises: 20260817_0051
"""

import sqlalchemy as sa
from alembic import op

revision = "20260823_0052"
down_revision = "20260817_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_action_traces",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("action_id", sa.String(length=96), nullable=False),
        sa.Column("tool_name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("version", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=64), nullable=False, server_default="official_catalog"),
        sa.Column("summary", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["connection_id"], ["integration_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_integration_action_traces_workspace_id", "integration_action_traces", ["workspace_id"])
    op.create_index("ix_integration_action_traces_connection_id", "integration_action_traces", ["connection_id"])
    op.create_index("ix_integration_action_traces_actor_user_id", "integration_action_traces", ["actor_user_id"])
    op.create_index("ix_integration_action_traces_provider", "integration_action_traces", ["provider"])
    op.create_index("ix_integration_action_traces_workspace_created", "integration_action_traces", ["workspace_id", "created_at"])
    op.create_index("ix_integration_action_traces_workspace_action", "integration_action_traces", ["workspace_id", "action_id"])
    op.create_index("ix_integration_action_traces_workspace_status", "integration_action_traces", ["workspace_id", "status"])


def downgrade() -> None:
    op.drop_table("integration_action_traces")
