"""add tenant-bound Agent run event log

Revision ID: 20260906_0059
Revises: 20260902_0058
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260906_0059"
down_revision = "20260902_0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_conversations_id_workspace", "conversations", ["id", "workspace_id"])
    op.create_table(
        "agent_run_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("thread_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=32), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column("phase", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=True),
        sa.Column(
            "detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["conversation_id", "workspace_id"],
            ["conversations.id", "conversations.workspace_id"],
            name="fk_agent_run_events_conversation_workspace",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "sequence", name="uq_agent_run_events_run_sequence"),
    )
    op.create_index("ix_agent_run_events_actor_user_id", "agent_run_events", ["actor_user_id"])
    op.create_index("ix_agent_run_events_thread_id", "agent_run_events", ["thread_id"])
    op.create_index("ix_agent_run_events_run_id", "agent_run_events", ["run_id"])
    op.create_index(
        "ix_agent_run_events_workspace_conversation_id",
        "agent_run_events",
        ["workspace_id", "conversation_id", "id"],
    )
    op.create_index(
        "ix_agent_run_events_workspace_run_sequence",
        "agent_run_events",
        ["workspace_id", "run_id", "sequence"],
    )


def downgrade() -> None:
    op.drop_table("agent_run_events")
    op.drop_constraint("uq_conversations_id_workspace", "conversations", type_="unique")
