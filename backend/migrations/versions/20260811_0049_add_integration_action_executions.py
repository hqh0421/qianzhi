"""add durable integration action executions

Revision ID: 20260811_0049
Revises: 20260811_0048
"""

import sqlalchemy as sa
from alembic import op

revision = "20260811_0049"
down_revision = "20260811_0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_action_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=False),
        sa.Column("action_id", sa.String(length=96), nullable=False),
        sa.Column("idempotency_key_hash", sa.String(length=64), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="in_progress"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("result_payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["connection_id"], ["integration_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "action_id",
            "idempotency_key_hash",
            name="uq_integration_action_executions_connection_action_key",
        ),
    )
    op.create_index(
        "ix_integration_action_executions_workspace_id",
        "integration_action_executions",
        ["workspace_id"],
    )
    op.create_index(
        "ix_integration_action_executions_connection_id",
        "integration_action_executions",
        ["connection_id"],
    )
    op.create_index(
        "ix_integration_action_executions_actor_user_id",
        "integration_action_executions",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_integration_action_executions_workspace_status",
        "integration_action_executions",
        ["workspace_id", "status"],
    )


def downgrade() -> None:
    op.drop_table("integration_action_executions")
