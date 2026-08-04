"""drop unreferenced legacy workflow columns

Revision ID: 20260804_0036
Revises: 20260804_0035
Create Date: 2026-08-04
"""

from alembic import op

revision = "20260804_0036"
down_revision = "20260804_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # These columns are not mapped by the current ORM and have no application
    # references. IF EXISTS keeps the migration safe for fresh databases.
    op.execute("ALTER TABLE workflows DROP COLUMN IF EXISTS published_version_id")
    op.execute("ALTER TABLE workflow_runs DROP COLUMN IF EXISTS updated_at")
    op.execute("ALTER TABLE workflow_step_runs DROP COLUMN IF EXISTS updated_at")


def downgrade() -> None:
    # The old columns have no current data contract and are intentionally not
    # recreated by downgrade.
    pass
