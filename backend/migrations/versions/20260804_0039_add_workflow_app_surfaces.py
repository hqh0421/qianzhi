"""add workflow app surface controls

Revision ID: 20260804_0039
Revises: 20260804_0038
"""

import sqlalchemy as sa
from alembic import op

revision = "20260804_0039"
down_revision = "20260804_0038b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("workflow_tools")}
    if "tool_enabled" not in columns:
        op.add_column(
            "workflow_tools",
            sa.Column("tool_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        )
    if "assistant_enabled" not in columns:
        op.add_column(
            "workflow_tools",
            sa.Column("assistant_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
    if "api_enabled" not in columns:
        op.add_column(
            "workflow_tools",
            sa.Column("api_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
    if "assistant_welcome_message" not in columns:
        op.add_column(
            "workflow_tools",
            sa.Column("assistant_welcome_message", sa.Text(), nullable=False, server_default=sa.text("''")),
        )


def downgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("workflow_tools")}
    for column in ("assistant_welcome_message", "api_enabled", "assistant_enabled", "tool_enabled"):
        if column in columns:
            op.drop_column("workflow_tools", column)
