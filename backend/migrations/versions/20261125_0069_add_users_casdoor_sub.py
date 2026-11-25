"""统一登录绑定字段（P25 试点）：Casdoor sub 与本地用户一一对应。

UNIQUE + 可空：未绑定（密码登录）的存量用户不受影响；一个 Casdoor 身份最多绑一个本地账号。

Revision ID: 20261125_0069
Revises: 20261112_0068
"""

from alembic import op
import sqlalchemy as sa

revision = "20261125_0069"
down_revision = "20261112_0068"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("casdoor_sub", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_users_casdoor_sub", "users", ["casdoor_sub"])


def downgrade() -> None:
    op.drop_constraint("uq_users_casdoor_sub", "users", type_="unique")
    op.drop_column("users", "casdoor_sub")
