"""add model multimodal capability

Revision ID: 20260831_0055
Revises: 20260827_0054
Create Date: 2026-08-31
"""

import sqlalchemy as sa
from alembic import op

revision = "20260831_0055"
down_revision = "20260827_0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "model_configs",
        sa.Column("multimodal_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("model_configs", "multimodal_enabled")
