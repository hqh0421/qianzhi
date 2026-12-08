"""触发运行执行租约（03 持久队列/跨实例 lifecycle，v3.0）：

run 表即持久队列——queued 投递、认领执行、执行租约（lease TTL+心跳）、
孤儿收割（interrupted）。两列支撑认领互斥与失联接管。
列与 app.models.agent_trigger.AgentTriggerRun 一致。
Revision ID: 20261208_0075
Revises: 20261203_0074
"""

import sqlalchemy as sa
from alembic import op

revision = "20261208_0075"
down_revision = "20261203_0074"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_trigger_runs",
        sa.Column("execution_lease_owner", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "agent_trigger_runs",
        sa.Column("execution_lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_agent_trigger_runs_status_lease",
        "agent_trigger_runs",
        ["status", "execution_lease_expires_at"],
    )
    # 存量 running 孤儿（历史进程内执行的残留）：如实标注为失联中断，指向接管通道。
    op.execute(
        "UPDATE agent_trigger_runs SET status = 'interrupted', "
        "terminal_reason = 'legacy_orphan_running: 进程内执行的存量运行无执行租约，如实标注；"
        "agent 目标可经会话接管续跑' WHERE status = 'running'"
    )


def downgrade() -> None:
    op.drop_index("ix_agent_trigger_runs_status_lease", table_name="agent_trigger_runs")
    op.drop_column("agent_trigger_runs", "execution_lease_expires_at")
    op.drop_column("agent_trigger_runs", "execution_lease_owner")
