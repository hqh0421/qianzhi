"""add workflow tool api keys

Revision ID: 20260804_0038
Revises: 20260804_0037
"""

import sqlalchemy as sa
from alembic import op

revision = "20260804_0038"
down_revision = "20260804_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "workflow_tool_api_keys" not in inspector.get_table_names():
        op.create_table(
            "workflow_tool_api_keys",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("workflow_tool_id", sa.String(length=64), sa.ForeignKey("workflow_tools.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("key_prefix", sa.String(length=20), nullable=False),
            sa.Column("key_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        )

    inspector = sa.inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("workflow_tool_api_keys")}
    if "ix_workflow_tool_api_keys_workspace_id" not in indexes:
        op.create_index("ix_workflow_tool_api_keys_workspace_id", "workflow_tool_api_keys", ["workspace_id"])
    if "ix_workflow_tool_api_keys_workflow_tool_id" not in indexes:
        op.create_index("ix_workflow_tool_api_keys_workflow_tool_id", "workflow_tool_api_keys", ["workflow_tool_id"])


def downgrade() -> None:
    if "workflow_tool_api_keys" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("workflow_tool_api_keys")
