"""Add oidc_binding_tickets table for persistent Casdoor binding tickets.

Revision ID: 20261218_0080
Revises: 20261215_0079
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261218_0080"
down_revision = "20261215_0079"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "oidc_binding_tickets",
        sa.Column("ticket_hash", sa.String(length=64), primary_key=True),
        sa.Column("profile", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_oidc_binding_tickets_expires_at", "oidc_binding_tickets", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_oidc_binding_tickets_expires_at", table_name="oidc_binding_tickets")
    op.drop_table("oidc_binding_tickets")
