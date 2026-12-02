"""常驻任务与事件触发（模块 17 期一，v2.8）：统一 Trigger 契约 + 运行记录表

agent_triggers：{触发源, 事件过滤, 目标, 输入映射, 预算, 频率上限, 幂等键} 单一结构
（FR-1，cron 与事件共用）；agent_trigger_runs：每次自主运行的可检索记录（FR-9~11）。
列与 app.models.agent_trigger.AgentTrigger / AgentTriggerRun 一致。

Revision ID: 20261202_0072
Revises: 20261125_0071
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261202_0072"
down_revision = "20261125_0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_triggers",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("trigger_type", sa.String(length=16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("paused_reason", sa.Text(), nullable=False),
        sa.Column("schedule_type", sa.String(length=16), nullable=True),
        sa.Column("interval_minutes", sa.Integer(), nullable=True),
        sa.Column("time_of_day", sa.String(length=5), nullable=True),
        sa.Column("weekdays", JSONB(), nullable=False),

        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_id", sa.String(length=64), nullable=True),
        sa.Column("last_status", sa.String(length=20), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.Column("recent_runs", JSONB(), nullable=False),
        sa.Column("webhook_secret", sa.String(length=128), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=True),
        sa.Column("event_filter", JSONB(), nullable=False),
        sa.Column("target_type", sa.String(length=16), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("input_mapping", JSONB(), nullable=False),
        sa.Column("budget", JSONB(), nullable=False),
        sa.Column("min_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("max_concurrency", sa.Integer(), nullable=False),
        sa.Column("idempotency_window_seconds", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("circuit_paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("circuit_last_error", sa.Text(), nullable=False),
        sa.Column("filtered_count", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_triggers_workspace_id", "agent_triggers", ["workspace_id"])
    op.create_index("ix_agent_triggers_trigger_type", "agent_triggers", ["trigger_type"])
    op.create_index("ix_agent_triggers_enabled", "agent_triggers", ["enabled"])
    op.create_index("ix_agent_triggers_status", "agent_triggers", ["status"])
    op.create_index("ix_agent_triggers_next_run_at", "agent_triggers", ["next_run_at"])
    op.create_index("ix_agent_triggers_event_type", "agent_triggers", ["event_type"])

    op.create_table(
        "agent_trigger_runs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("trigger_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("trigger_type", sa.String(length=16), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=True),
        sa.Column("event_summary", sa.Text(), nullable=False),
        sa.Column("input_snapshot", JSONB(), nullable=False),
        sa.Column("run_ref_type", sa.String(length=16), nullable=True),
        sa.Column("run_ref_id", sa.String(length=64), nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("terminal_reason", sa.Text(), nullable=False),
        sa.Column("cost", JSONB(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_trigger_runs_trigger_id", "agent_trigger_runs", ["trigger_id"])
    op.create_index("ix_agent_trigger_runs_workspace_id", "agent_trigger_runs", ["workspace_id"])
    op.create_index("ix_agent_trigger_runs_status", "agent_trigger_runs", ["status"])
    op.create_index("ix_agent_trigger_runs_trigger_dedup", "agent_trigger_runs", ["trigger_id", "dedup_key"])


def downgrade() -> None:
    op.drop_index("ix_agent_trigger_runs_status", table_name="agent_trigger_runs")
    op.drop_index("ix_agent_trigger_runs_workspace_id", table_name="agent_trigger_runs")
    op.drop_index("ix_agent_trigger_runs_trigger_dedup", table_name="agent_trigger_runs")
    op.drop_index("ix_agent_trigger_runs_trigger_id", table_name="agent_trigger_runs")
    op.drop_table("agent_trigger_runs")
    op.drop_index("ix_agent_triggers_event_type", table_name="agent_triggers")
    op.drop_index("ix_agent_triggers_next_run_at", table_name="agent_triggers")
    op.drop_index("ix_agent_triggers_status", table_name="agent_triggers")
    op.drop_index("ix_agent_triggers_enabled", table_name="agent_triggers")
    op.drop_index("ix_agent_triggers_trigger_type", table_name="agent_triggers")
    op.drop_index("ix_agent_triggers_workspace_id", table_name="agent_triggers")
    op.drop_table("agent_triggers")
