"""add skill package provenance and resources

Revision ID: 20260715_0011
Revises: 20260715_0010
Create Date: 2026-07-15
"""

from alembic import op

revision = "20260715_0011"
down_revision = "20260715_0010"
branch_labels = None
depends_on = None


def upgrade():
    # Local development creates ORM tables on startup. Keep this migration
    # idempotent when a table was created from a newer model before Alembic ran.
    op.execute(
        """
        ALTER TABLE workspace_skills
        ADD COLUMN IF NOT EXISTS source_type VARCHAR(32) NOT NULL DEFAULT 'manual',
        ADD COLUMN IF NOT EXISTS source_url VARCHAR(2000) NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS source_ref VARCHAR(255) NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS source_path VARCHAR(1000) NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS version VARCHAR(64) NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS content_hash VARCHAR(64) NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS package_manifest JSONB NOT NULL DEFAULT '{}'::jsonb,
        ADD COLUMN IF NOT EXISTS package_files JSONB NOT NULL DEFAULT '{}'::jsonb,
        ADD COLUMN IF NOT EXISTS trust_status VARCHAR(32) NOT NULL DEFAULT 'unverified'
        """
    )


def downgrade():
    for column in (
        "trust_status",
        "package_files",
        "package_manifest",
        "content_hash",
        "version",
        "source_path",
        "source_ref",
        "source_url",
        "source_type",
    ):
        op.drop_column("workspace_skills", column)
