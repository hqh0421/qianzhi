"""add harness releases

Revision ID: 20261110_0066
Revises: 20261110_0065
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261110_0066"
down_revision = "20261110_0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "harness_releases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("subagent_id", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("source_experiment_id", sa.String(length=36), nullable=True),
        sa.Column("source_candidate_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("spec_override", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("note", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("adopted_by", sa.String(length=36), nullable=True),
        sa.Column("adopted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rollback_reason", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_experiment_id"], ["harness_experiments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["adopted_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "subagent_id", "revision", name="uq_harness_releases_revision"
        ),
    )
    op.create_index("ix_harness_releases_workspace_id", "harness_releases", ["workspace_id"])
    op.create_index("ix_harness_releases_subagent_id", "harness_releases", ["subagent_id"])
    op.create_index("ix_harness_releases_status", "harness_releases", ["status"])
    op.create_index("ix_harness_releases_subagent", "harness_releases", ["workspace_id", "subagent_id"])
    # 单一 active：并发采纳靠数据库兜底，不靠先查后写的应用逻辑
    op.create_index(
        "uq_harness_releases_active",
        "harness_releases",
        ["workspace_id", "subagent_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index("uq_harness_releases_active", table_name="harness_releases")
    op.drop_index("ix_harness_releases_subagent", table_name="harness_releases")
    op.drop_index("ix_harness_releases_status", table_name="harness_releases")
    op.drop_index("ix_harness_releases_subagent_id", table_name="harness_releases")
    op.drop_index("ix_harness_releases_workspace_id", table_name="harness_releases")
    op.drop_table("harness_releases")
