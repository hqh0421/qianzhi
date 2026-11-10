"""add RSI blind judgements and candidate verdicts

Revision ID: 20261110_0065
Revises: 20261110_0064
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261110_0065"
down_revision = "20261110_0064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "harness_judgements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("experiment_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("candidate_id", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=120), nullable=False),
        sa.Column("slot_order", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("consistent", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("round_winners", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("slot_winners", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence_for", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence_against", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("invalid_reason", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("judge_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["harness_experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "experiment_id", "candidate_id", "case_id", name="uq_harness_judgements_pair"
        ),
    )
    op.create_index("ix_harness_judgements_experiment_id", "harness_judgements", ["experiment_id"])
    op.create_index("ix_harness_judgements_workspace_id", "harness_judgements", ["workspace_id"])
    op.create_index("ix_harness_judgements_outcome", "harness_judgements", ["outcome"])
    op.create_index(
        "ix_harness_judgements_experiment", "harness_judgements", ["experiment_id", "candidate_id"]
    )

    op.create_table(
        "harness_experiment_verdicts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("experiment_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("candidate_id", sa.String(length=64), nullable=False),
        sa.Column("judge_outcome", sa.String(length=16), nullable=False),
        sa.Column("better_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("same_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("worse_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("inconsistent_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("position_bias", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("gate_eligible", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("blockers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("judge_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("judged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["harness_experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("experiment_id", "candidate_id", name="uq_harness_verdicts_candidate"),
    )
    op.create_index(
        "ix_harness_experiment_verdicts_experiment_id",
        "harness_experiment_verdicts",
        ["experiment_id"],
    )
    op.create_index(
        "ix_harness_experiment_verdicts_workspace_id",
        "harness_experiment_verdicts",
        ["workspace_id"],
    )
    op.create_index(
        "ix_harness_experiment_verdicts_judge_outcome",
        "harness_experiment_verdicts",
        ["judge_outcome"],
    )
    op.create_index(
        "ix_harness_experiment_verdicts_gate_eligible",
        "harness_experiment_verdicts",
        ["gate_eligible"],
    )
    op.create_index(
        "ix_harness_verdicts_experiment", "harness_experiment_verdicts", ["experiment_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_harness_verdicts_experiment", table_name="harness_experiment_verdicts")
    op.drop_index(
        "ix_harness_experiment_verdicts_gate_eligible", table_name="harness_experiment_verdicts"
    )
    op.drop_index(
        "ix_harness_experiment_verdicts_judge_outcome", table_name="harness_experiment_verdicts"
    )
    op.drop_index(
        "ix_harness_experiment_verdicts_workspace_id", table_name="harness_experiment_verdicts"
    )
    op.drop_index(
        "ix_harness_experiment_verdicts_experiment_id", table_name="harness_experiment_verdicts"
    )
    op.drop_table("harness_experiment_verdicts")

    op.drop_index("ix_harness_judgements_experiment", table_name="harness_judgements")
    op.drop_index("ix_harness_judgements_outcome", table_name="harness_judgements")
    op.drop_index("ix_harness_judgements_workspace_id", table_name="harness_judgements")
    op.drop_index("ix_harness_judgements_experiment_id", table_name="harness_judgements")
    op.drop_table("harness_judgements")
