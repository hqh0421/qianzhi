"""add workspace skill verification audit fields

Revision ID: 20260803_0033
Revises: 20260803_0032
Create Date: 2026-08-03
"""

from alembic import op

revision = "20260803_0033"
down_revision = "20260803_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE workspace_skills ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ")
    op.execute("ALTER TABLE workspace_skills ADD COLUMN IF NOT EXISTS verified_by VARCHAR(36)")


def downgrade() -> None:
    op.execute("ALTER TABLE workspace_skills DROP COLUMN IF EXISTS verified_by")
    op.execute("ALTER TABLE workspace_skills DROP COLUMN IF EXISTS verified_at")
