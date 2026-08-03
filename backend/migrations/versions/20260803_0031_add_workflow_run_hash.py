"""add workflow definition hash to workflow runs

Revision ID: 20260803_0031
Revises: 20260803_0030
Create Date: 2026-08-03
"""

from alembic import op

revision = "20260803_0031"
down_revision = "20260803_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0030 was already applied in some development databases before the run
    # hash was added to its source file. Conditional DDL repairs those schemas
    # while remaining safe for databases that already contain the column.
    op.execute("ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS workflow_hash VARCHAR(64)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_workflow_runs_workflow_hash "
        "ON workflow_runs (workflow_hash)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_workflow_runs_workflow_hash")
    op.execute("ALTER TABLE workflow_runs DROP COLUMN IF EXISTS workflow_hash")
