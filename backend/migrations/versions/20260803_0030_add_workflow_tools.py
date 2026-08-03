"""add immutable workflow tool publications

Revision ID: 20260803_0030
Revises: 20260730_0029
Create Date: 2026-08-03
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260803_0030"
down_revision = "20260730_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workflow_runs", sa.Column("workflow_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_workflow_runs_workflow_hash", "workflow_runs", ["workflow_hash"])
    op.create_table(
        "workflow_tools",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("source_workflow_id", sa.String(length=64), nullable=False),
        sa.Column("tool_key", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("active_revision_id", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_workflow_id"], ["workflows.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "tool_key", name="uq_workflow_tool_workspace_key"),
        sa.UniqueConstraint("workspace_id", "source_workflow_id", name="uq_workflow_tool_workspace_workflow"),
    )
    op.create_index("ix_workflow_tools_workspace_id", "workflow_tools", ["workspace_id"])
    op.create_index("ix_workflow_tools_source_workflow_id", "workflow_tools", ["source_workflow_id"])

    op.create_table(
        "workflow_tool_revisions",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workflow_tool_id", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_workflow_hash", sa.String(length=64), nullable=False),
        sa.Column("workflow_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("input_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("field_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("risk_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("successful_run_id", sa.String(length=64), nullable=True),
        sa.Column("published_by", sa.String(length=36), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["workflow_tool_id"], ["workflow_tools.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["published_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workflow_tool_id", "version", name="uq_workflow_tool_revision_version"),
    )
    op.create_index("ix_workflow_tool_revisions_workflow_tool_id", "workflow_tool_revisions", ["workflow_tool_id"])
    op.create_foreign_key(
        "fk_workflow_tools_active_revision",
        "workflow_tools",
        "workflow_tool_revisions",
        ["active_revision_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_workflow_tools_active_revision", "workflow_tools", type_="foreignkey")
    op.drop_index("ix_workflow_tool_revisions_workflow_tool_id", table_name="workflow_tool_revisions")
    op.drop_table("workflow_tool_revisions")
    op.drop_index("ix_workflow_tools_source_workflow_id", table_name="workflow_tools")
    op.drop_index("ix_workflow_tools_workspace_id", table_name="workflow_tools")
    op.drop_table("workflow_tools")
    op.drop_index("ix_workflow_runs_workflow_hash", table_name="workflow_runs")
    op.drop_column("workflow_runs", "workflow_hash")
