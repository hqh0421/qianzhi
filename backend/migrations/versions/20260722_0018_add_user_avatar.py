"""add user avatar for personal profile

Revision ID: 20260722_0018
Revises: 20260722_0017
Create Date: 2026-07-22
"""

import sqlalchemy as sa
from alembic import op

revision = "20260722_0018"
down_revision = "20260722_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar")
