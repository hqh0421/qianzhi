"""计划一等数据结构（AgentOS 阶段一，v3.0）：agent_plans 表。

计划三形态的数据底座：draft（生成态：模型 write_todos 产出的步骤编排，
版本化全保留）/ approved（批准态：计划最小面的批准动作）/ pinned（钉住态：
批准后的固定计划，供定时/触发复跑）。审计视图 = 计划版本 × 事件流投影
（18/FR-10 v2.0 结论：事件流为审计视图数据源，plan 关联键随本表落地）。
Revision ID: 20261208_0076
Revises: 20261208_0075
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261208_0076"
down_revision = "20261208_0075"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_plans",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("conversation_id", sa.String(length=64), nullable=True),
        sa.Column("thread_id", sa.String(length=128), nullable=True),
        sa.Column("source_run_id", sa.String(length=64), nullable=True),
        sa.Column("plan_revision", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="draft",
        ),  # draft / approved / pinned / retired
        sa.Column("title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("steps", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("pinned_schedule", JSONB, nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_plans_workspace_status", "agent_plans", ["workspace_id", "status"])
    op.create_index(
        "ix_agent_plans_conversation_revision",
        "agent_plans",
        ["conversation_id", "plan_revision"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_plans_conversation_revision", table_name="agent_plans")
    op.drop_index("ix_agent_plans_workspace_status", table_name="agent_plans")
    op.drop_table("agent_plans")
