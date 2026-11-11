"""add harness optimizations

Revision ID: 20261111_0067
Revises: 20261110_0066
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261111_0067"
down_revision = "20261110_0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "harness_optimizations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("subagent_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("phase", sa.String(length=24), nullable=False, server_default="baseline"),
        sa.Column("focus", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("budget_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_candidates", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("judge_model_config_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("baseline_experiment_id", sa.String(length=36), nullable=True),
        sa.Column("candidate_experiment_id", sa.String(length=36), nullable=True),
        sa.Column("recommendation", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("recommendation_label", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("eligible_candidate_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("error_message", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["baseline_experiment_id"], ["harness_experiments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["candidate_experiment_id"], ["harness_experiments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_harness_optimizations_workspace_id", "harness_optimizations", ["workspace_id"])
    op.create_index(
        "ix_harness_optimizations_subagent", "harness_optimizations", ["workspace_id", "subagent_id"]
    )
    op.create_index(
        "ix_harness_optimizations_workspace_status", "harness_optimizations", ["workspace_id", "status"]
    )


def downgrade() -> None:
    op.drop_index("ix_harness_optimizations_workspace_status", table_name="harness_optimizations")
    op.drop_index("ix_harness_optimizations_subagent", table_name="harness_optimizations")
    op.drop_index("ix_harness_optimizations_workspace_id", table_name="harness_optimizations")
    op.drop_table("harness_optimizations")
