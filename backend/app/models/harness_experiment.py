"""RSI 实验与实验 run：与生产会话数据物理隔离（FR-7）。

为什么单独建表而不是复用 conversations/messages：
实验会产生大量"用户永远不会看到"的轨迹，混进会话表会污染产品数据、拖慢会话查询，
也无法满足"实验产物与生产会话隔离"。这里只保留判定需要的摘要（token、状态、输出片段），
完整轨迹归明鉴 Experiment 保存。
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

EXPERIMENT_STATUS_PENDING = "pending"


class HarnessExperiment(TimestampMixin, Base):
    """一次优化实验：基线 + 若干候选在固定任务集上的对比。"""

    __tablename__ = "harness_experiments"
    __table_args__ = (
        Index("ix_harness_experiments_workspace_status", "workspace_id", "status"),
        Index("ix_harness_experiments_subagent", "workspace_id", "subagent_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subagent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=EXPERIMENT_STATUS_PENDING, index=True)
    # 快照本轮任务集（caseId/分集/输入），保证实验可重放；任务集文件的变更不影响历史实验
    task_set: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    baseline_spec: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    candidates: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    budget_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    used_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class HarnessExperimentRun(TimestampMixin, Base):
    """一条 (variant, case) 执行记录。variant 为 baseline 或候选 ID。"""

    __tablename__ = "harness_experiment_runs"
    __table_args__ = (
        UniqueConstraint("experiment_id", "variant", "case_id", name="uq_harness_experiment_runs_variant_case"),
        Index("ix_harness_experiment_runs_status", "experiment_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("harness_experiments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variant: Mapped[str] = mapped_column(String(64), nullable=False)
    case_id: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", index=True)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
