"""add RSI harness candidate bindings

Revision ID: 20261110_0063
Revises: 20260911_0062
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261110_0063"
down_revision = "20260911_0062"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "harness_candidate_bindings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("candidate_id", sa.String(length=64), nullable=False),
        sa.Column("experiment_id", sa.String(length=64), nullable=False),
        sa.Column("subagent_id", sa.String(length=64), nullable=False),
        sa.Column("spec_override", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("spec_fingerprint", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_reason", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "conversation_id", name="uq_harness_candidate_bindings_conversation"),
    )
    op.create_index(
        "ix_harness_candidate_bindings_workspace_id",
        "harness_candidate_bindings",
        ["workspace_id"],
    )
    op.create_index(
        "ix_harness_candidate_bindings_candidate_id",
        "harness_candidate_bindings",
        ["candidate_id"],
    )
    op.create_index(
        "ix_harness_candidate_bindings_experiment_id",
        "harness_candidate_bindings",
        ["experiment_id"],
    )
    op.create_index(
        "ix_harness_candidate_bindings_status",
        "harness_candidate_bindings",
        ["status"],
    )
    op.create_index(
        "ix_harness_candidate_bindings_expires_at",
        "harness_candidate_bindings",
        ["expires_at"],
    )
    # 委派路径的唯一热路径：workspace + conversation 定值查一条。
    op.create_index(
        "ix_harness_candidate_bindings_lookup",
        "harness_candidate_bindings",
        ["workspace_id", "conversation_id", "status"],
    )
    op.create_index(
        "ix_harness_candidate_bindings_candidate",
        "harness_candidate_bindings",
        ["workspace_id", "candidate_id", "status"],
    )


def downgrade() -> None:
    op.drop_table("harness_candidate_bindings")
