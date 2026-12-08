"""计划一等数据结构（AgentOS 阶段一，v3.0）。

计划是收口判据（PRODUCT_DIRECTION §版本域）：v2 = AgentOS 阶段一+二承载代，
收口判据 = 计划作为一等数据结构完成。三形态：

* ``draft``——生成态：模型 ``write_todos`` 产出的步骤编排，版本化全保留
  （审计需要历史，draft 不覆盖旧行）；
* ``approved``——批准态：计划最小面的批准动作（人审编排，批准后可执行/钉住）；
* ``pinned``——钉住态：固定计划（fixed plan），供定时/触发确定性复跑
  （工作流新语义 = 被钉住的计划）。

审计视图 = 计划版本 × agent_events 事件流投影（18/FR-10 v2.0 结论）。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

PLAN_STATUS_DRAFT = "draft"
PLAN_STATUS_APPROVED = "approved"
PLAN_STATUS_PINNED = "pinned"
PLAN_STATUS_RETIRED = "retired"

#: 计划状态的合法迁移（状态机即规范：非法迁移在服务层拒绝）。
PLAN_STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    PLAN_STATUS_DRAFT: (PLAN_STATUS_APPROVED, PLAN_STATUS_RETIRED),
    PLAN_STATUS_APPROVED: (PLAN_STATUS_PINNED, PLAN_STATUS_RETIRED),
    PLAN_STATUS_PINNED: (PLAN_STATUS_RETIRED,),
    PLAN_STATUS_RETIRED: (),
}


class AgentPlan(TimestampMixin, Base):
    """一等计划行：版本化、可审批、可钉住、可投影审计。"""

    __tablename__ = "agent_plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    #: 同一会话内单调递增（draft 全保留——审计视图需要历史版本）
    plan_revision: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default=PLAN_STATUS_DRAFT)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")

    #: write_todos 契约形态：[{step, activeForm, status}]
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)

    #: 钉住态的调度规格（cron/event，复用 17 模块触发语义的引用形态）
    pinned_schedule: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def can_transition_to(self, target: str) -> bool:
        return target in PLAN_STATUS_TRANSITIONS.get(self.status, ())
