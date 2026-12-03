"""开放接入面（模块 07 §11 · 07/FR-V2-4，v2.9.4）：个人接入凭据表

列与 app.models.agent_access_token.AgentAccessToken 一致。
Revision ID: 20261203_0073
Revises: 20261202_0072
"""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0073"
down_revision = "20261202_0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_access_tokens",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_prefix", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_access_tokens_workspace_id", "agent_access_tokens", ["workspace_id"])
    op.create_index("ix_agent_access_tokens_user_id", "agent_access_tokens", ["user_id"])
    op.create_index("ix_agent_access_tokens_token_hash", "agent_access_tokens", ["token_hash"])
    op.create_index("ix_agent_access_tokens_status", "agent_access_tokens", ["status"])


def downgrade() -> None:
    op.drop_index("ix_agent_access_tokens_status", table_name="agent_access_tokens")
    op.drop_index("ix_agent_access_tokens_token_hash", table_name="agent_access_tokens")
    op.drop_index("ix_agent_access_tokens_user_id", table_name="agent_access_tokens")
    op.drop_index("ix_agent_access_tokens_workspace_id", table_name="agent_access_tokens")
    op.drop_table("agent_access_tokens")
