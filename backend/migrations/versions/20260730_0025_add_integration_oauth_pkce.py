"""store encrypted OAuth PKCE verifier

Revision ID: 20260730_0025
Revises: 20260730_0024
Create Date: 2026-07-30
"""

import sqlalchemy as sa
from alembic import op


revision = "20260730_0025"
down_revision = "20260730_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "integration_oauth_states",
        sa.Column("code_verifier", sa.String(length=256), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("integration_oauth_states", "code_verifier")
