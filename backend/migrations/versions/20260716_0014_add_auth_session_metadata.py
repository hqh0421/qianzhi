"""add auth session device metadata

Revision ID: 20260716_0014
Revises: 20260716_0002
Create Date: 2026-07-16
"""

from alembic import op

revision = "20260716_0014"
down_revision = "20260716_0002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE auth_sessions ADD COLUMN IF NOT EXISTS ip_address VARCHAR(64) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE auth_sessions ADD COLUMN IF NOT EXISTS user_agent VARCHAR(512) NOT NULL DEFAULT ''")


def downgrade():
    op.execute("ALTER TABLE auth_sessions DROP COLUMN IF EXISTS user_agent")
    op.execute("ALTER TABLE auth_sessions DROP COLUMN IF EXISTS ip_address")
