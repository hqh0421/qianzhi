"""store Skill package metadata for workspace-scoped MinIO objects

Revision ID: 20260727_0021
Revises: 20260724_0020
Create Date: 2026-07-27
"""

import sqlalchemy as sa
from alembic import op

revision = "20260727_0021"
down_revision = "20260724_0020"
branch_labels = None
depends_on = None


def _column_exists(table_name, column_name):
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        result = conn.execute(
            sa.text(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_name = :table AND column_name = :column
                """
            ),
            {"table": table_name, "column": column_name},
        )
        return result.first() is not None
    return False


def upgrade() -> None:
    if not _column_exists("workspace_skills", "package_object_key"):
        op.add_column(
            "workspace_skills",
            sa.Column("package_object_key", sa.String(length=1200), nullable=False, server_default=""),
        )
    if not _column_exists("workspace_skills", "package_filename"):
        op.add_column(
            "workspace_skills",
            sa.Column("package_filename", sa.String(length=255), nullable=False, server_default=""),
        )
    if not _column_exists("workspace_skills", "package_size"):
        op.add_column(
            "workspace_skills",
            sa.Column("package_size", sa.BigInteger(), nullable=False, server_default="0"),
        )
    if not _column_exists("workspace_skills", "package_mime_type"):
        op.add_column(
            "workspace_skills",
            sa.Column(
                "package_mime_type",
                sa.String(length=100),
                nullable=False,
                server_default="application/zip",
            ),
        )


def downgrade() -> None:
    op.drop_column("workspace_skills", "package_mime_type")
    op.drop_column("workspace_skills", "package_size")
    op.drop_column("workspace_skills", "package_filename")
    op.drop_column("workspace_skills", "package_object_key")
