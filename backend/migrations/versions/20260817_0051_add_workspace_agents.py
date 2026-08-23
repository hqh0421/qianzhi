"""add V1 workspace agent drafts, revisions, and bindings

Revision ID: 20260817_0051
Revises: 20260811_0050
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260817_0051"
down_revision = "20260811_0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The first version of this migration accidentally reused the Graph RAG
    # 0046 revision id. Some development databases may already contain all
    # three tables even though Alembic could not record this branch reliably.
    # Treat that complete schema as applied; reject a partial schema instead of
    # silently producing a half-created Agent registry.
    existing_tables = set(sa.inspect(op.get_bind()).get_table_names())
    agent_tables = {"workspace_agents", "workspace_agent_revisions", "workspace_agent_bindings"}
    present_tables = existing_tables & agent_tables
    if present_tables == agent_tables:
        return
    if present_tables:
        missing = ", ".join(sorted(agent_tables - present_tables))
        raise RuntimeError(f"Workspace Agent schema is partial; missing tables: {missing}")

    op.create_table(
        "workspace_agents",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="通用"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("schema_version", sa.String(length=16), nullable=False, server_default="1"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "draft_spec", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "published_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("published_by", sa.String(length=64), nullable=True),
        sa.Column("disabled_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "name", name="uq_workspace_agents_workspace_name"),
    )
    op.create_index("ix_workspace_agents_workspace_id", "workspace_agents", ["workspace_id"])
    op.create_index("ix_workspace_agents_name", "workspace_agents", ["name"])
    op.create_index("ix_workspace_agents_status", "workspace_agents", ["status"])

    op.create_table(
        "workspace_agent_revisions",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.String(length=16), nullable=False, server_default="1"),
        sa.Column(
            "snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("published_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["agent_id"], ["workspace_agents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agent_id", "revision", name="uq_workspace_agent_revision"),
    )
    op.create_index("ix_workspace_agent_revisions_agent_id", "workspace_agent_revisions", ["agent_id"])
    op.create_index("ix_workspace_agent_revisions_workspace_id", "workspace_agent_revisions", ["workspace_id"])

    op.create_table(
        "workspace_agent_bindings",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["agent_id"], ["workspace_agents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "agent_id", name="uq_workspace_agent_binding"),
    )
    op.create_index("ix_workspace_agent_bindings_workspace_id", "workspace_agent_bindings", ["workspace_id"])
    op.create_index("ix_workspace_agent_bindings_agent_id", "workspace_agent_bindings", ["agent_id"])


def downgrade() -> None:
    op.drop_table("workspace_agent_bindings")
    op.drop_table("workspace_agent_revisions")
    op.drop_table("workspace_agents")
