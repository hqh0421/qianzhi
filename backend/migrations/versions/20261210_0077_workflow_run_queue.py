"""工作流运行持久队列（V30-WP-03-1，v3.0）。

队列载体选型 = PostgreSQL 表 + 租约/fencing（与 agent 触发域/内核准入票据
同款真实门禁模式，见 docs/tech/workflow/WORKFLOW_RUN_QUEUE_DESIGN.md 设计注记）。
与 workflow_runs 1:1（run_id 唯一），本表只承载调度态：
queued（入队待认领）→ leased（worker 持租约执行）→ completed / cancelled / expired；
leased 可回 queued（租约过期回收、暂停后重入）。cancel_requested /
pause_requested 为生命周期标志列（03-4 跨实例 lifecycle 消费），wake_at 为
durable wait 唤醒点（03-5 durable approval 消费），attempt 记录重入队次数，
fencing_token 单调递增（旧 worker 提交被拒的依据）。
列与 app.models.workflow_run_queue.WorkflowRunQueue 一致。
Revision ID: 20261210_0077
Revises: 20261208_0076
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261210_0077"
down_revision = "20261208_0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workflow_run_queue",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        # queued / leased / completed / cancelled / expired
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("lease_owner", sa.String(length=64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_token", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("wake_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("pause_requested", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payload", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", name="uq_workflow_run_queue_run"),
    )
    op.create_index(
        "ix_workflow_run_queue_status_wake",
        "workflow_run_queue",
        ["status", "wake_at"],
    )
    op.create_index(
        "ix_workflow_run_queue_workspace_status",
        "workflow_run_queue",
        ["workspace_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_workflow_run_queue_workspace_status", table_name="workflow_run_queue")
    op.drop_index("ix_workflow_run_queue_status_wake", table_name="workflow_run_queue")
    op.drop_table("workflow_run_queue")
