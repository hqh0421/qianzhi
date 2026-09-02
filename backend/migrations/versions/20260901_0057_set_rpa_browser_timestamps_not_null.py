"""set rpa browser task timestamps not null

Revision ID: 20260901_0057
Revises: 20260901_0056
Create Date: 2026-09-01

0056 建表时漏写了时间戳列的 nullable=False，与 ORM 模型（Mapped[datetime]）
不一致，导致 alembic check 失败。本迁移修复已应用 0056 的存量库。
"""

import sqlalchemy as sa
from alembic import op

revision = "20260901_0057"
down_revision = "20260901_0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "rpa_browser_tasks", "created_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )
    op.alter_column(
        "rpa_browser_tasks", "updated_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )
    op.alter_column(
        "rpa_browser_steps", "created_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )
    op.alter_column(
        "rpa_browser_checkpoints", "created_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )


def downgrade() -> None:
    op.alter_column(
        "rpa_browser_checkpoints", "created_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
    op.alter_column(
        "rpa_browser_steps", "created_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
    op.alter_column(
        "rpa_browser_tasks", "updated_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
    op.alter_column(
        "rpa_browser_tasks", "created_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
