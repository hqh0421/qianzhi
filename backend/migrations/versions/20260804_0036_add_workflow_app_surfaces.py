"""add workflow app surface controls

Revision ID: 20260804_0036
Revises: 20260804_0035
"""

import sqlalchemy as sa
from alembic import op

revision = "20260804_0036"
down_revision = "20260804_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "workflow_tools",
        sa.Column("tool_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "workflow_tools",
        sa.Column("assistant_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "workflow_tools",
        sa.Column("api_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "workflow_tools",
        sa.Column("assistant_welcome_message", sa.Text(), nullable=False, server_default=sa.text("''")),
    )


def downgrade() -> None:
    op.drop_column("workflow_tools", "assistant_welcome_message")
    op.drop_column("workflow_tools", "api_enabled")
    op.drop_column("workflow_tools", "assistant_enabled")
    op.drop_column("workflow_tools", "tool_enabled")
