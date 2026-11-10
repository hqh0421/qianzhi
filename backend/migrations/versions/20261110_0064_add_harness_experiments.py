"""add RSI harness experiments and runs

Revision ID: 20261110_0064
Revises: 20261110_0063
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261110_0064"
down_revision = "20261110_0063"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "harness_experiments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("subagent_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("task_set", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("baseline_spec", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("candidates", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("budget_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_harness_experiments_workspace_id", "harness_experiments", ["workspace_id"])
    op.create_index("ix_harness_experiments_status", "harness_experiments", ["status"])
    op.create_index(
        "ix_harness_experiments_workspace_status", "harness_experiments", ["workspace_id", "status"]
    )
    op.create_index("ix_harness_experiments_subagent", "harness_experiments", ["workspace_id", "subagent_id"])

    op.create_table(
        "harness_experiment_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("experiment_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("variant", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("error_message", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["harness_experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "experiment_id", "variant", "case_id", name="uq_harness_experiment_runs_variant_case"
        ),
    )
    op.create_index("ix_harness_experiment_runs_experiment_id", "harness_experiment_runs", ["experiment_id"])
    op.create_index("ix_harness_experiment_runs_workspace_id", "harness_experiment_runs", ["workspace_id"])
    op.create_index("ix_harness_experiment_runs_status", "harness_experiment_runs", ["status"])
    op.create_index(
        "ix_harness_experiment_runs_status_2", "harness_experiment_runs", ["experiment_id", "status"]
    )


def downgrade() -> None:
    op.drop_index("ix_harness_experiment_runs_status_2", table_name="harness_experiment_runs")
    op.drop_index("ix_harness_experiment_runs_status", table_name="harness_experiment_runs")
    op.drop_index("ix_harness_experiment_runs_workspace_id", table_name="harness_experiment_runs")
    op.drop_index("ix_harness_experiment_runs_experiment_id", table_name="harness_experiment_runs")
    op.drop_table("harness_experiment_runs")
    op.drop_index("ix_harness_experiments_subagent", table_name="harness_experiments")
    op.drop_index("ix_harness_experiments_workspace_status", table_name="harness_experiments")
    op.drop_index("ix_harness_experiments_status", table_name="harness_experiments")
    op.drop_index("ix_harness_experiments_workspace_id", table_name="harness_experiments")
    op.drop_table("harness_experiments")
