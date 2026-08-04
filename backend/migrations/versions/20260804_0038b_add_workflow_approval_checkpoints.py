"""add durable workflow approval checkpoints

Revision ID: 20260804_0038
Revises: 20260804_0037
Create Date: 2026-08-04
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260804_0038b"
down_revision = "20260804_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workflow_runs", sa.Column("actor_user_id", sa.String(length=100), nullable=True))
    op.add_column("workflow_runs", sa.Column("approval_id", sa.String(length=96), nullable=True))
    op.add_column("workflow_runs", sa.Column("approval_status", sa.String(length=24), nullable=True))
    op.add_column("workflow_runs", sa.Column("approval_key", sa.String(length=128), nullable=True))
    op.add_column("workflow_runs", sa.Column("approval_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "workflow_runs",
        sa.Column("checkpoint", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.create_index("ix_workflow_runs_actor_user_id", "workflow_runs", ["actor_user_id"])
    op.create_unique_constraint("uq_workflow_runs_approval_id", "workflow_runs", ["approval_id"])


def downgrade() -> None:
    op.drop_constraint("uq_workflow_runs_approval_id", "workflow_runs", type_="unique")
    op.drop_index("ix_workflow_runs_actor_user_id", table_name="workflow_runs")
    op.drop_column("workflow_runs", "checkpoint")
    op.drop_column("workflow_runs", "approval_expires_at")
    op.drop_column("workflow_runs", "approval_key")
    op.drop_column("workflow_runs", "approval_status")
    op.drop_column("workflow_runs", "approval_id")
    op.drop_column("workflow_runs", "actor_user_id")
