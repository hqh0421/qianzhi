"""add Notion MCP OAuth metadata

Revision ID: 20260811_0048
Revises: 20260811_0047
"""

import sqlalchemy as sa
from alembic import op

revision = "20260811_0048"
down_revision = "20260811_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "integration_oauth_states",
        sa.Column("oauth_metadata", sa.String(length=4096), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("integration_oauth_states", "oauth_metadata")
