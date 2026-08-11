"""comment graph extraction candidate timestamps

Revision ID: 20260811_0047
Revises: 20260811_0046
"""

import sqlalchemy as sa
from alembic import op

revision = "20260811_0047"
down_revision = "20260811_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "graph_extraction_candidates",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        existing_nullable=False,
        comment="创建时间",
    )
    op.alter_column(
        "graph_extraction_candidates",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        existing_nullable=False,
        comment="更新时间",
    )


def downgrade() -> None:
    op.alter_column(
        "graph_extraction_candidates",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        existing_nullable=False,
        comment=None,
    )
    op.alter_column(
        "graph_extraction_candidates",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        existing_nullable=False,
        comment=None,
    )
