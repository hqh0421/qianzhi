"""repair missing parser_id on knowledge_bases

Revision ID: 20260716_0014
Revises: 20260716_0013
Create Date: 2026-07-16
"""

from alembic import op

revision = "20260716_0014"
down_revision = "20260716_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Repair databases whose migration version advanced without the column."""
    op.execute(
        """
        ALTER TABLE knowledge_bases
        ADD COLUMN IF NOT EXISTS parser_id VARCHAR(32) NOT NULL DEFAULT 'paddle_ocr'
        """
    )


def downgrade() -> None:
    # parser_id belongs to revision 20260709_0004. This repair revision must not
    # remove it when downgrading to a revision where the column is still expected.
    pass
