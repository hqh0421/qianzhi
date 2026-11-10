"""盲评明细与候选级结论（FR-9/FR-10）。

为什么明细要落库、不能只存聚合数字：
一次"候选更优"的结论背后是 N 条 case × 2 轮判定，审计要能回答"哪条 case 判优、
证据引用了什么原文、两轮是否一致"。只存 `better=4/same=1` 这种汇总，出问题时
没有任何复盘空间。

表结构与判定内核一一对应，不做二次加工：
`HarnessJudgement` 对应 `PairJudgement`，`HarnessExperimentVerdict` 对应
`CandidateVerdict` + `GateVerdict`。字段名差异只在于 JSONB 存 tuple。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class HarnessJudgement(TimestampMixin, Base):
    """一对（基线 vs 某候选在某 case）的互反盲评结果。"""

    __tablename__ = "harness_judgements"
    __table_args__ = (
        UniqueConstraint(
            "experiment_id", "candidate_id", "case_id", name="uq_harness_judgements_pair"
        ),
        Index("ix_harness_judgements_experiment", "experiment_id", "candidate_id"),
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
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    case_id: Mapped[str] = mapped_column(String(120), nullable=False)
    # 槽位顺序（candidate_first / baseline_first），审计重算的入口
    slot_order: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    outcome: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    consistent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    round_winners: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    slot_winners: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evidence_for: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evidence_against: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    reason: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    invalid_reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    judge_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class HarnessExperimentVerdict(TimestampMixin, Base):
    """某候选在本实验上的最终结论 + 门禁结果。一个候选一行。"""

    __tablename__ = "harness_experiment_verdicts"
    __table_args__ = (
        UniqueConstraint("experiment_id", "candidate_id", name="uq_harness_verdicts_candidate"),
        Index("ix_harness_verdicts_experiment", "experiment_id"),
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
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    judge_outcome: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    better_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    same_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    worse_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inconsistent_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    position_bias: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gate_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    blockers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    reasons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    judge_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


__all__ = ["HarnessExperimentVerdict", "HarnessJudgement"]
