"""add durable rpa browser tasks

Revision ID: 20260901_0056
Revises: 20260831_0055
Create Date: 2026-09-01
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260901_0056"
down_revision = "20260831_0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rpa_browser_tasks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workspace_id", sa.String(100), nullable=False),
        sa.Column("actor_user_id", sa.String(100), nullable=False),
        sa.Column("conversation_id", sa.String(100), nullable=True),
        sa.Column("browser_session_hash", sa.String(64), nullable=False),
        sa.Column("origin", sa.String(500), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("execution_mode", sa.String(32), nullable=False, server_default="agent_planned"),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("checkpoint", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("workflow_definition", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for column in ("workspace_id", "actor_user_id", "conversation_id", "browser_session_hash", "status", "failure_code"):
        op.create_index(f"ix_rpa_browser_tasks_{column}", "rpa_browser_tasks", [column])
    op.create_table(
        "rpa_browser_steps",
        sa.Column("id", sa.String(96), primary_key=True),
        sa.Column("task_id", sa.String(64), sa.ForeignKey("rpa_browser_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("target_hash", sa.String(32), nullable=True),
        sa.Column("snapshot_id", sa.String(128), nullable=True),
        sa.Column("navigation_version", sa.Integer(), nullable=True),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("postcondition_passed", sa.Boolean(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_rpa_browser_steps_task_id", "rpa_browser_steps", ["task_id"])
    op.create_index("ix_rpa_browser_steps_action", "rpa_browser_steps", ["action"])
    op.create_index("ix_rpa_browser_steps_status", "rpa_browser_steps", ["status"])
    op.create_index("ix_rpa_browser_steps_failure_code", "rpa_browser_steps", ["failure_code"])
    op.create_table(
        "rpa_browser_checkpoints",
        sa.Column("id", sa.String(96), primary_key=True),
        sa.Column("task_id", sa.String(64), sa.ForeignKey("rpa_browser_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("state", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("resumable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_rpa_browser_checkpoints_task_id", "rpa_browser_checkpoints", ["task_id"])


def downgrade() -> None:
    op.drop_table("rpa_browser_checkpoints")
    op.drop_table("rpa_browser_steps")
    op.drop_table("rpa_browser_tasks")
