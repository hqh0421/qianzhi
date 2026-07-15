"""add skill package provenance and resources

Revision ID: 20260715_0011
Revises: 20260715_0010
Create Date: 2026-07-15
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260715_0011"
down_revision = "20260715_0010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("workspace_skills", sa.Column("source_type", sa.String(32), nullable=False, server_default="manual"))
    op.add_column("workspace_skills", sa.Column("source_url", sa.String(2000), nullable=False, server_default=""))
    op.add_column("workspace_skills", sa.Column("source_ref", sa.String(255), nullable=False, server_default=""))
    op.add_column("workspace_skills", sa.Column("source_path", sa.String(1000), nullable=False, server_default=""))
    op.add_column("workspace_skills", sa.Column("version", sa.String(64), nullable=False, server_default=""))
    op.add_column("workspace_skills", sa.Column("content_hash", sa.String(64), nullable=False, server_default=""))
    op.add_column(
        "workspace_skills",
        sa.Column("package_manifest", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column(
        "workspace_skills",
        sa.Column("package_files", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column(
        "workspace_skills",
        sa.Column("trust_status", sa.String(32), nullable=False, server_default="unverified"),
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
