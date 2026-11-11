"""一键优化编排记录（FR-18）：客户只发起一次，只关心最终结论。

一次优化跨两场实验（基线 → 候选），中间还有提案与盲评；只看任一实验都回答不了
"现在到哪一步、该采纳哪个候选"。这张表是编排状态与结论的唯一事实源，
不复制实验、判定、发布三张表的内容，只存关联 ID 与阶段。
"""

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"

PHASE_BASELINE = "baseline"
PHASE_PROPOSE = "propose"
PHASE_CANDIDATES = "candidates"
PHASE_JUDGE = "judge"
PHASE_COMPLETED = "completed"


class HarnessOptimization(TimestampMixin, Base):
    """一次「一键优化」的完整生命周期。"""

    __tablename__ = "harness_optimizations"
    __table_args__ = (
        Index("ix_harness_optimizations_subagent", "workspace_id", "subagent_id"),
        Index("ix_harness_optimizations_workspace_status", "workspace_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subagent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=STATUS_QUEUED)
    phase: Mapped[str] = mapped_column(String(24), nullable=False, default=PHASE_BASELINE)
    focus: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    budget_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_candidates: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    # 判定模型必须在发起时确定并固化：中途换模型会让同一份报告前后口径不一致
    judge_model_config_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    baseline_experiment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("harness_experiments.id", ondelete="SET NULL"),
        nullable=True,
    )
    candidate_experiment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("harness_experiments.id", ondelete="SET NULL"),
        nullable=True,
    )
    # 判定结论的可读摘要：前端无需理解 verdict/judgement 明细即可给出采纳建议
    recommendation: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    recommendation_label: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    eligible_candidate_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


__all__ = [
    "HarnessOptimization",
    "PHASE_BASELINE",
    "PHASE_PROPOSE",
    "PHASE_CANDIDATES",
    "PHASE_JUDGE",
    "PHASE_COMPLETED",
    "STATUS_QUEUED",
    "STATUS_RUNNING",
    "STATUS_SUCCEEDED",
    "STATUS_FAILED",
]
