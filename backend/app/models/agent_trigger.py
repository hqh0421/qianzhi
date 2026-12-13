"""常驻任务与事件触发（模块 17）：统一 Trigger 契约与运行记录。

FR-1：``{触发源, 事件过滤, 目标, 输入映射, 预算, 频率上限, 幂等键}`` 单一结构——
计划任务（interval/daily/weekly，复用工作流调度的表单化词汇，FR-16 不写表达式）
与事件触发（webhook/event）共用同一张表，不建两套。

§7 边界：未声明预算的 Trigger 不得保存（budget 必填，服务层 fail-closed 校验）；
不允许自动创建/克隆 Agent 或自动修改自身触发条件（本表只由人经 API 维护）。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

TRIGGER_TYPE_CRON = "cron"
TRIGGER_TYPE_WEBHOOK = "webhook"
TRIGGER_TYPE_EVENT = "event"
TRIGGER_TYPES = (TRIGGER_TYPE_CRON, TRIGGER_TYPE_WEBHOOK, TRIGGER_TYPE_EVENT)

TARGET_TYPE_AGENT = "agent"
TARGET_TYPE_WORKFLOW = "workflow"
TARGET_TYPES = (TARGET_TYPE_AGENT, TARGET_TYPE_WORKFLOW)

TRIGGER_STATUS_ACTIVE = "active"
TRIGGER_STATUS_PAUSED = "paused"
TRIGGER_STATUS_CIRCUIT_OPEN = "circuit_open"

BUDGET_REQUIRED_KEYS = ("max_steps", "max_tokens", "max_duration_seconds", "max_tool_calls")


class AgentTrigger(TimestampMixin, Base):
    """统一 Trigger 定义（模块 17 FR-1）。"""

    __tablename__ = "agent_triggers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    trigger_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default=TRIGGER_STATUS_ACTIVE, nullable=False, index=True)
    paused_reason: Mapped[str] = mapped_column(Text, default="")

    # ── cron 源（表单化词汇，与 workflow_schedules 同口径；FR-16 不写表达式） ──
    schedule_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # interval/daily/weekly
    interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_of_day: Mapped[str | None] = mapped_column(String(5), nullable=True)
    weekdays: Mapped[list] = mapped_column(JSONB, default=list)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    recent_runs: Mapped[list] = mapped_column(JSONB, default=list)  # 最近 N 次运行摘要（FR-15 面板）

    # ── webhook 源（§7.4 密钥按工作区隔离、可单独轮换；仅创建/轮换时返回一次） ──
    webhook_secret: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # ── event 源（期一站内事件；邮件/IM 频道留期二） ──
    event_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    event_filter: Mapped[dict] = mapped_column(JSONB, default=dict)

    # ── 目标与输入映射 ──
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    input_mapping: Mapped[dict] = mapped_column(JSONB, default=dict)

    # ── 预算（§7.2 必填）：max_steps / max_tokens / max_duration_seconds / max_tool_calls ──
    budget: Mapped[dict] = mapped_column(JSONB, default=dict)

    # ── 频率 / 并发 / 幂等（FR-5/6） ──
    min_interval_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_concurrency: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    idempotency_window_seconds: Mapped[int] = mapped_column(Integer, default=3600, nullable=False)

    # ── 熔断（FR-7）：连续失败计数与自动暂停时刻 ──
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    circuit_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    circuit_last_error: Mapped[str] = mapped_column(Text, default="")

    # ── FR-3 先过滤后唤醒：不满足条件的丢弃计数（轻量记录，0 模型调用） ──
    filtered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_by: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AgentTriggerRun(TimestampMixin, Base):
    """触发运行记录（FR-9~11）：可回答"谁触发、为什么触发、花了多少、做了什么"。"""

    __tablename__ = "agent_trigger_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    trigger_id: Mapped[str] = mapped_column(String(64), index=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    trigger_type: Mapped[str] = mapped_column(String(16), nullable=False)
    event_type: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # 事件摘要与输入快照（FR-7 熔断要求保留最后一次输入）
    event_summary: Mapped[str] = mapped_column(Text, default="")
    input_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)

    # 执行引用：统一 Core 的会话/工作流运行（触发只是新入口，执行复用既有语义）
    run_ref_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # agent_session/workflow_run
    run_ref_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # FR-5 幂等去重键（webhook=事件体哈希；cron 不使用）
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # running / succeeded / failed / cancelled / filtered / budget_exhausted
    # v3.0 03 持久队列扩展：queued（投递待认领）/ interrupted（执行租约失联收割）
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    # 执行租约（03 持久队列/跨实例 lifecycle）：认领互斥 + 失联收割（interrupted）。
    # agent 会话本体 durable（快照+挂起表），run 层租约只管「谁在执行这段编排」。
    execution_lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    execution_lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    terminal_reason: Mapped[str] = mapped_column(Text, default="")
    cost: Mapped[dict] = mapped_column(JSONB, default=dict)  # tokens / duration_ms / tool_calls
    delivery_snapshot: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    delivery_review: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
