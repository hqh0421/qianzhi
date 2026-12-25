"""工作流运行持久队列模型（V30-WP-03-1，v3.0）。

队列载体 = PostgreSQL 表 + 租约/fencing（设计注记见
docs/tech/workflow/WORKFLOW_RUN_QUEUE_DESIGN.md）。与 workflow_runs 1:1
（run_id 唯一约束），本表只承载调度态——执行状态仍在 workflow_runs /
step_runs，两表职责分离：队列行可安全删除重建，运行记录不可。

状态机（`QUEUE_STATUS_TRANSITIONS` 即规范，repo 层强制）：

    queued ──claim──▶ leased ──complete──▶ completed
      ▲                 │   ├──cancel──▶  cancelled
      │                 │   ├──expire───▶  expired
      │                 ├──wait(审批等待)──▶ queued（wake_at=审批截止，租约释放）
      │                 └──pause(安全点)──▶ paused
      ├──pause(未认领直暂停)──────────────▶│
      ├──expire(等待超时未批准)──────────▶ expired
      └──resume(重入队)◀───────────────────┘

paused（V30-WP-03-4）= durable pause：租约已释放（不占 worker），续跑基准随
payload["resume"] 保存，恢复即重新入队（attempt+1）由任一 worker 续跑。

durable wait（V30-WP-03-5）= 审批等待落库释放：worker 收到引擎的 waiting_approval
信号后，fenced 落 checkpoint（``payload["resume"]``，含 approvalId/nextIndex）、行回
``queued`` 并带 ``wake_at``（= 审批截止时间），租约释放——``queued`` 且 ``wake_at``
未到不参与认领。批准：清 ``wake_at`` + ``payload["approvedApprovalId"]``（立即可
认领，worker 经 checkpoint 续跑入口续跑）；拒绝：→ cancelled；到期未批准：→ expired
（worker tick 到期扫描 + 认领兜底，均 fenced）。

cancel_requested / pause_requested 是生命周期标志列（03-4 跨实例 lifecycle
消费）；wake_at 是 durable wait 唤醒点（03-5 durable approval 消费）；
fencing_token 单调递增——旧 worker 在 fencing 校验下不得提交。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

QUEUE_STATUS_QUEUED = "queued"
QUEUE_STATUS_LEASED = "leased"
QUEUE_STATUS_COMPLETED = "completed"
QUEUE_STATUS_CANCELLED = "cancelled"
QUEUE_STATUS_EXPIRED = "expired"
QUEUE_STATUS_PAUSED = "paused"
QUEUE_STATUS_OUTCOME_UNKNOWN = "outcome_unknown"

#: 状态机即规范：非法迁移在 repo 层拒绝（AC2）。
QUEUE_STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    QUEUE_STATUS_QUEUED: (
        QUEUE_STATUS_LEASED,
        QUEUE_STATUS_CANCELLED,
        QUEUE_STATUS_PAUSED,  # 未认领：请求即暂停，无 worker 消费（03-4）
        QUEUE_STATUS_EXPIRED,  # durable wait 到期未批准（03-5：审批等待行超时收口）
    ),
    QUEUE_STATUS_LEASED: (
        QUEUE_STATUS_COMPLETED,
        QUEUE_STATUS_OUTCOME_UNKNOWN,
        QUEUE_STATUS_CANCELLED,
        QUEUE_STATUS_EXPIRED,
        QUEUE_STATUS_QUEUED,  # 租约过期回收
        QUEUE_STATUS_PAUSED,  # worker 在安全点收口，释放租约（03-4）
    ),
    QUEUE_STATUS_PAUSED: (QUEUE_STATUS_QUEUED,),  # 恢复即重新入队
    QUEUE_STATUS_COMPLETED: (),
    QUEUE_STATUS_OUTCOME_UNKNOWN: (),
    QUEUE_STATUS_CANCELLED: (),
    QUEUE_STATUS_EXPIRED: (),
}


def can_transition(current: str, target: str) -> bool:
    return target in QUEUE_STATUS_TRANSITIONS.get(current, ())


class WorkflowRunQueue(Base, TimestampMixin):
    """工作流运行队列行：调度态与租约（与 workflow_runs 1:1）。"""

    __tablename__ = "workflow_run_queue"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    #: 1:1 关联 workflow_runs.id（唯一约束保证同 run 不重复入队）
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    workflow_id: Mapped[str] = mapped_column(String(128), nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default=QUEUE_STATUS_QUEUED)

    #: worker 实例标识（lease 持有者）与到期时间；过期可被其他 worker 认领
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    #: 单调递增：每次 claim = max+1；旧 worker 提交按此校验被拒（03-4）
    fencing_token: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    #: 重入队次数（租约过期回收 / 暂停恢复累计）
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    #: durable wait 唤醒点（03-5）：queued 且 wake_at 未到不参与认领
    wake_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    #: 生命周期标志（03-4 跨实例 lifecycle：取消/暂停落库，worker 检查点消费）
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pause_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    #: 调度附加载荷（触发来源/输入引用等；执行输入仍以 workflow_runs 为准）
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    last_error: Mapped[str] = mapped_column(Text, default="")

    def can_transition_to(self, target: str) -> bool:
        return can_transition(self.status, target)
