"""工作流运行队列仓库（V30-WP-03-1，v3.0）。

状态机强制（`QUEUE_STATUS_TRANSITIONS`）：合法迁移放行、非法迁移抛
`QueueStatusError`。认领语义与内核准入票据/触发域执行器同款真实门禁模式：

* **claim**：``FOR UPDATE SKIP LOCKED`` 候选 + ``status='queued'`` 条件更新
  （CAS）——两连接并发认领同一 run 只有一方成功（AC3）；
* **fencing**：认领时 ``fencing_token = COALESCE(max, 0) + 1``（per run 单调
  递增），旧 worker 提交按令牌校验被拒（03-4 接入提交路径）；
* **常规租约过期回收**：``leased`` 且 ``lease_expires_at < now()`` → 回 queued
  （attempt+1），其他 worker 可重新认领；已越过 HTTP 写边界的运行进入 outcome_unknown。
* **租户隔离**：除入队外全部读写带 ``workspace_id`` 条件（AC4——租户 B
  不能读取/续租/取消租户 A 的队列记录）；
* **paused（03-4）**：``request_pause`` 对 queued 行直接暂停（无 worker 消费）、
  对 leased 行置标志；worker 在安全点 ``pause``（fenced，续跑基准入
  ``payload["resume"]``，租约释放）；``resume`` 仅 paused 可恢复（行锁 CAS），
  回 queued 后由任一 worker 经 ``run_workflow(resume_checkpoint=...)`` 续跑；
* **pg_notify（03-4）**：入队/取消/暂停/恢复在事务内 ``pg_notify``——NOTIFY
  是事务性的（commit 后送达），worker 收到即唤醒主循环；通知只是加速，
  轮询始终是兜底；
* **durable wait（03-5）**：``set_wake_at``（fenced leased→queued + wake_at，租约释放，
  checkpoint 入 ``payload["resume"]``）、``clear_wake_at``（批准：清唤醒点立即可认领，
  批准凭证入 ``payload["approvedApprovalId"]``）、``cancel_wait``（拒绝→cancelled）、
  ``mark_expired``（到期→expired；状态机补 queued→expired）与 ``expired_waits`` 巡检候选。
  claim 候选条件含 ``wake_at <= now``——等待未到期不认领；到期行可被认领，由 worker
  认领后兜底收口 expired（扫描与认领的竞态下不重入引擎）。
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text

from app.libs.logging import get_logger
from app.models.workflow_run import WorkflowRun
from app.models.workflow_run_queue import (
    QUEUE_STATUS_CANCELLED,
    QUEUE_STATUS_COMPLETED,
    QUEUE_STATUS_EXPIRED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_OUTCOME_UNKNOWN,
    QUEUE_STATUS_PAUSED,
    QUEUE_STATUS_QUEUED,
    QUEUE_STATUS_TRANSITIONS,
    WorkflowRunQueue,
)

logger = get_logger("repo.workflow_run_queue")

#: 默认租约 TTL 与认领批量（03-2 worker 心跳续租覆盖生产参数）
DEFAULT_LEASE_TTL_SECONDS = 90
DEFAULT_CLAIM_BATCH = 5

#: 队列生命周期通知通道（03-4）：worker LISTEN 本通道，收到即唤醒认领循环。
NOTIFY_CHANNEL = "workflow_queue_lifecycle"
OUTCOME_GUARD_KEY = "directHttpWriteMayHaveRun"
OUTCOME_UNKNOWN_OUTPUT = "该运行的外部请求结果未知。请按运行 ID 核对外部回执；系统不会自动重放。"


class QueueStatusError(ValueError):
    """非法队列状态迁移。"""


class QueueRecordMissingError(LookupError):
    """队列记录不存在或不属于该工作区（统一 404 口径）。"""


class WorkflowRunQueueRepository:
    def __init__(self, session) -> None:
        self._session = session

    # ------------------------------------------------------------------ 入队

    async def enqueue(
        self,
        *,
        run_id: str,
        workspace_id: str,
        workflow_id: str,
        payload: dict[str, Any] | None = None,
        wake_at: datetime | None = None,
        queue_id: str | None = None,
    ) -> WorkflowRunQueue:
        """入队（幂等：同 run_id 重复入队返回既有行——AC3-2 幂等口径的队列侧）。"""
        existing = (
            await self._session.execute(
                select(WorkflowRunQueue).where(WorkflowRunQueue.run_id == run_id)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        row = WorkflowRunQueue(
            id=queue_id or str(uuid.uuid4()),
            run_id=run_id,
            workspace_id=workspace_id,
            workflow_id=workflow_id,
            status=QUEUE_STATUS_QUEUED,
            payload=payload or {},
            wake_at=wake_at,
        )
        self._session.add(row)
        await self._session.flush()
        await self._notify("enqueue", row)
        return row

    # ------------------------------------------------------------------ 认领

    async def claim(
        self,
        *,
        lease_owner: str,
        lease_ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS,
        limit: int = DEFAULT_CLAIM_BATCH,
        now: datetime | None = None,
    ) -> list[WorkflowRunQueue]:
        """认领 queued 行（SKIP LOCKED 候选 + CAS 条件更新，fencing 单调递增）。"""
        now = now or datetime.now(UTC)
        lease_expiry = now + timedelta(seconds=lease_ttl_seconds)
        claimed: list[WorkflowRunQueue] = []
        candidate_ids = (
            select(WorkflowRunQueue.id)
            .where(
                WorkflowRunQueue.status == QUEUE_STATUS_QUEUED,
                # durable wait：wake_at 未到不参与认领（03-5 语义）
                (WorkflowRunQueue.wake_at.is_(None)) | (WorkflowRunQueue.wake_at <= now),
                WorkflowRunQueue.cancel_requested.is_(False),
            )
            .order_by(WorkflowRunQueue.created_at.asc())
            .limit(max(1, limit))
            .with_for_update(skip_locked=True)
        )
        rows = (
            (
                await self._session.execute(
                    select(WorkflowRunQueue).where(WorkflowRunQueue.id.in_(candidate_ids))
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            # per run fencing 单调递增
            max_token = (
                await self._session.execute(
                    select(func.max(WorkflowRunQueue.fencing_token)).where(
                        WorkflowRunQueue.run_id == row.run_id
                    )
                )
            ).scalar_one()
            row.status = QUEUE_STATUS_LEASED
            row.lease_owner = lease_owner
            row.lease_expires_at = lease_expiry
            row.fencing_token = int(max_token or 0) + 1
            row.attempt = row.attempt + 1
            # 唤醒点随认领消费（03-5）：queued+wake_at 严格表示「等待中」，到期被认领后不再残留
            row.wake_at = None
            claimed.append(row)
        if claimed:
            await self._session.flush()
            logger.info(
                "Queue claimed: count=%d owner=%s tokens=%s",
                len(claimed),
                lease_owner,
                [row.fencing_token for row in claimed],
            )
        return claimed

    async def renew_lease(
        self, run_id: str, *, workspace_id: str, lease_owner: str, lease_ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS
    ) -> WorkflowRunQueue | None:
        """心跳续租（03-2 worker）：仅 lease 持有者可续（owner 校验）。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None or row.lease_owner != lease_owner or row.status != QUEUE_STATUS_LEASED:
            return None
        row.lease_expires_at = datetime.now(UTC) + timedelta(seconds=lease_ttl_seconds)
        await self._session.flush()
        return row

    # ------------------------------------------------------------ 生命周期标志

    async def request_cancel(self, run_id: str, *, workspace_id: str) -> WorkflowRunQueue | None:
        """取消请求落库（03-4）：queued 直接终态；leased 标志位待 worker 检查点消费。

        行锁读（FOR UPDATE）：与认领事务互斥——认领先提交则本请求读到 leased 走
        标志位，不会把 worker 正在执行的行覆盖成终态。durable wait 行（03-5：queued
        且带 wake_at 的审批等待）同走直终态——等待中的取消即出队。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        if row.status == QUEUE_STATUS_QUEUED:
            self._assert_transition(row, QUEUE_STATUS_CANCELLED)
            row.status = QUEUE_STATUS_CANCELLED
            row.cancel_requested = True
            row.wake_at = None
            await self._session.flush()
            await self._notify("cancel", row)
        elif row.status == QUEUE_STATUS_LEASED:
            row.cancel_requested = True
            await self._session.flush()
            await self._notify("cancel", row)
        return row

    async def request_pause(self, run_id: str, *, workspace_id: str) -> WorkflowRunQueue | None:
        """暂停请求落库（03-4）：queued 直接 paused（无 worker 消费）；leased 置标志位，
        worker 在安全点落续跑基准后释放租约。其余状态原样返回（由调用方判非法）。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        if row.status == QUEUE_STATUS_QUEUED:
            self._assert_transition(row, QUEUE_STATUS_PAUSED)
            row.status = QUEUE_STATUS_PAUSED
            row.pause_requested = True
            await self._session.flush()
            await self._notify("pause", row)
        elif row.status == QUEUE_STATUS_LEASED:
            row.pause_requested = True
            await self._session.flush()
            await self._notify("pause", row)
        return row

    async def pause(
        self,
        run_id: str,
        *,
        workspace_id: str,
        lease_owner: str,
        fencing_token: int,
        resume_hint: dict[str, Any] | None = None,
    ) -> WorkflowRunQueue | None:
        """worker 安全点暂停收口（03-4，fenced）：leased → paused，租约释放
        （活动租约数归零），续跑基准随行保存到 ``payload["resume"]``。

        令牌被抢占的旧 worker 调用本方法与提交终态同款被拒（AC4）。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        if row.status != QUEUE_STATUS_LEASED:
            # queued→paused 虽合法，但那是请求方的直暂停；本方法只服务持租约的 worker
            raise QueueStatusError(f"仅 leased 的运行可在安全点暂停收口（当前状态：{row.status}）")
        self._assert_transition(row, QUEUE_STATUS_PAUSED)
        row.status = QUEUE_STATUS_PAUSED
        row.lease_owner = None
        row.lease_expires_at = None
        # JSONB 整体重赋值（原位改写不被变更追踪）
        row.payload = {**(row.payload or {}), "resume": dict(resume_hint or {})}
        await self._session.flush()
        logger.info(
            "Queue paused: run=%s owner=%s fencing=%s attempt=%s resumeKeys=%s",
            run_id, lease_owner, fencing_token, row.attempt, sorted(row.payload["resume"]),
        )
        return row

    async def resume(self, run_id: str, *, workspace_id: str) -> WorkflowRunQueue | None:
        """恢复（03-4）：仅 paused 可恢复——paused → queued（attempt+1），清
        pause_requested 与遗留 wake_at（恢复即立即可认领）。

        行锁 + 状态等值即 CAS：并发恢复只有一方成功（另一方读到已回 queued 的
        行而被拒），attempt 恰 +1。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        if row.status != QUEUE_STATUS_PAUSED:
            raise QueueStatusError(f"仅 paused 的运行可恢复（当前状态：{row.status}）")
        self._assert_transition(row, QUEUE_STATUS_QUEUED)
        row.status = QUEUE_STATUS_QUEUED
        row.pause_requested = False
        row.wake_at = None
        row.attempt += 1
        await self._session.flush()
        await self._notify("resume", row)
        return row

    # ------------------------------------------------------------------ 终态

    async def complete(
        self, run_id: str, *, workspace_id: str, lease_owner: str, fencing_token: int
    ) -> WorkflowRunQueue | None:
        """完成（fencing 校验：令牌不匹配的旧 worker 提交被拒）。"""
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        self._assert_transition(row, QUEUE_STATUS_COMPLETED)
        row.status = QUEUE_STATUS_COMPLETED
        row.lease_owner = None
        row.lease_expires_at = None
        await self._session.flush()
        return row

    async def cancel(
        self, run_id: str, *, workspace_id: str, lease_owner: str, fencing_token: int
    ) -> WorkflowRunQueue | None:
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        self._assert_transition(row, QUEUE_STATUS_CANCELLED)
        row.status = QUEUE_STATUS_CANCELLED
        row.lease_owner = None
        row.lease_expires_at = None
        await self._session.flush()
        return row

    async def require_live_claim(
        self, run_id: str, *, workspace_id: str, lease_owner: str, fencing_token: int
    ) -> WorkflowRunQueue:
        """Lock and refresh the exact claim before dispatch or terminal persistence."""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            raise QueueRecordMissingError("工作流运行记录不存在。")
        self._assert_fencing(row, fencing_token)
        if (
            row.status != QUEUE_STATUS_LEASED or row.lease_owner != lease_owner
            or row.lease_expires_at is None or row.lease_expires_at <= datetime.now(UTC)
        ):
            raise QueueStatusError("当前租约已失效，不执行该操作。")
        return row

    async def mark_http_write_dispatch(
        self, run_id: str, *, workspace_id: str, lease_owner: str, fencing_token: int
    ) -> None:
        row = await self.require_live_claim(
            run_id, workspace_id=workspace_id, lease_owner=lease_owner, fencing_token=fencing_token
        )
        if row.cancel_requested or row.pause_requested:
            raise QueueStatusError("运行已有暂停或取消请求，不执行外部请求。")
        row.payload = {**(row.payload or {}), OUTCOME_GUARD_KEY: True}
        await self._session.flush()

    async def quarantine_guarded_claim(
        self, run_id: str, *, workspace_id: str, lease_owner: str, fencing_token: int
    ) -> bool:
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None or not (row.payload or {}).get(OUTCOME_GUARD_KEY):
            return False
        self._assert_fencing(row, fencing_token)
        if row.status == QUEUE_STATUS_OUTCOME_UNKNOWN:
            return True
        if row.status != QUEUE_STATUS_LEASED or row.lease_owner != lease_owner:
            raise QueueStatusError("当前租约已失效，不重复收口。")
        await self._quarantine_http_outcome(row)
        return True

    async def _quarantine_http_outcome(self, row: WorkflowRunQueue) -> None:
        self._assert_transition(row, QUEUE_STATUS_OUTCOME_UNKNOWN)
        row.status = QUEUE_STATUS_OUTCOME_UNKNOWN
        row.lease_owner = None
        row.lease_expires_at = None
        row.last_error = OUTCOME_UNKNOWN_OUTPUT
        run = (await self._session.execute(select(WorkflowRun).where(
            WorkflowRun.id == row.run_id, WorkflowRun.tenant_id == row.workspace_id
        ))).scalar_one_or_none()
        if run is not None:
            run.status = QUEUE_STATUS_OUTCOME_UNKNOWN
            run.output = OUTCOME_UNKNOWN_OUTPUT
        await self._session.flush()

    async def requeue_on_lease_expiry(
        self, run_id: str, *, workspace_id: str, reason: str = "", now: datetime | None = None
    ) -> WorkflowRunQueue | None:
        """Settle only a still-expired lease; requeue only when no HTTP write was marked."""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None or row.status != QUEUE_STATUS_LEASED or row.lease_expires_at is None:
            return None
        if row.lease_expires_at >= (now or datetime.now(UTC)):
            return None
        if (row.payload or {}).get(OUTCOME_GUARD_KEY):
            await self._quarantine_http_outcome(row)
            return row
        self._assert_transition(row, QUEUE_STATUS_QUEUED)
        row.status = QUEUE_STATUS_QUEUED
        row.lease_owner = None
        row.lease_expires_at = None
        row.attempt += 1
        if reason:
            row.last_error = reason[:2000]
        await self._session.flush()
        return row

    async def mark_expired(
        self,
        run_id: str,
        *,
        workspace_id: str,
        fencing_token: int,
        reason: str = "",
        event: str = "approval_expired",
        now: datetime | None = None,
    ) -> WorkflowRunQueue | None:
        """标记过期（fenced）：leased 行过期，或 durable wait 到期未批准的 queued 等待行
        （03-5）→ expired。

        行锁读：到期扫描的候选读与本次写入之间行若被重新认领（令牌 +1）或批准（wake_at
        清空），按已提交的最新行判定——令牌不符即拒；queued 行须仍在等待且唤醒点已到
        （批准不改令牌，只清 wake_at），否则拒，不覆盖已批准/未到期的行。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        if row.status == QUEUE_STATUS_QUEUED and (row.wake_at is None or row.wake_at > (now or datetime.now(UTC))):
            raise QueueStatusError("仅唤醒点已到的等待行可标记过期（当前行不在等待中或尚未到期）")
        self._assert_transition(row, QUEUE_STATUS_EXPIRED)
        row.status = QUEUE_STATUS_EXPIRED
        row.wake_at = None
        row.lease_owner = None
        row.lease_expires_at = None
        if reason:
            row.last_error = reason[:2000]
        await self._session.flush()
        await self._notify(event, row)
        return row

    async def set_wake_at(
        self,
        run_id: str,
        *,
        workspace_id: str,
        lease_owner: str,
        fencing_token: int,
        wake_at: datetime,
        resume_hint: dict[str, Any] | None = None,
    ) -> WorkflowRunQueue | None:
        """durable wait（03-5，fenced）：leased → queued 并落 ``wake_at``，租约释放
        （活动租约数归零，worker 不再被占用）；续跑基准随行保存到 ``payload["resume"]``，
        上一轮的批准凭证出队（新的等待尚未被批准）。

        行锁读 + 令牌校验：租约已被接管的旧 worker 不得释放新持有者的租约。事务内
        ``pg_notify``（event=waiting_approval）。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        self._assert_transition(row, QUEUE_STATUS_QUEUED)
        row.status = QUEUE_STATUS_QUEUED
        row.wake_at = wake_at
        row.lease_owner = None
        row.lease_expires_at = None
        payload = dict(row.payload or {})
        if resume_hint is not None:
            payload["resume"] = dict(resume_hint)
        payload.pop("approvedApprovalId", None)
        # JSONB 整体重赋值（原位改写不被变更追踪）
        row.payload = payload
        await self._session.flush()
        await self._notify("waiting_approval", row)
        return row

    async def clear_wake_at(
        self, run_id: str, *, workspace_id: str, approved_approval_id: str
    ) -> WorkflowRunQueue | None:
        """等待唤醒（03-5，审批批准）：queued 的等待行清 ``wake_at``（立即可认领），
        批准凭证入 ``payload["approvedApprovalId"]``，attempt+1（批准 = 重新入队）。

        行锁 + 状态/等待等值即 CAS：并发批准只一方成功。行不在等待（已被认领执行中、
        已批准、已出队）抛 ``QueueStatusError``——调用方整体回滚，不覆盖进行中的状态。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        if row.status != QUEUE_STATUS_QUEUED or row.wake_at is None:
            raise QueueStatusError(f"运行当前不在审批等待中，无法受理批准（队列状态：{row.status}）")
        row.wake_at = None
        payload = dict(row.payload or {})
        payload["approvedApprovalId"] = approved_approval_id
        row.payload = payload
        row.attempt += 1
        await self._session.flush()
        await self._notify("approval_approved", row)
        return row

    async def cancel_wait(self, run_id: str, *, workspace_id: str, reason: str = "") -> WorkflowRunQueue | None:
        """等待作废（03-5，审批拒绝）：queued 的等待行 → cancelled（运行不再续跑）。

        与 ``clear_wake_at`` 同款行锁 + 等待等值校验：非等待行抛 ``QueueStatusError``。"""
        row = await self._get_tenant_checked(run_id, workspace_id, for_update=True)
        if row is None:
            return None
        if row.status != QUEUE_STATUS_QUEUED or row.wake_at is None:
            raise QueueStatusError(f"运行当前不在审批等待中，无法受理拒绝（队列状态：{row.status}）")
        self._assert_transition(row, QUEUE_STATUS_CANCELLED)
        row.status = QUEUE_STATUS_CANCELLED
        row.wake_at = None
        if reason:
            row.last_error = reason[:2000]
        await self._session.flush()
        await self._notify("approval_rejected", row)
        return row

    # ------------------------------------------------------------------ 查询

    async def get(self, run_id: str, *, workspace_id: str, for_update: bool = False) -> WorkflowRunQueue | None:
        """按 run_id + 工作区读取；``for_update`` 供「读-判-写」需与并发请求互斥的调用方。"""
        return await self._get_tenant_checked(run_id, workspace_id, for_update=for_update)

    async def expired_leases(self, *, now: datetime | None = None, limit: int = 50) -> list[WorkflowRunQueue]:
        """租约过期巡检候选（03-3 worker 启动/周期巡检用；跨工作区——收割器口径）。"""
        now = now or datetime.now(UTC)
        rows = (
            (
                await self._session.execute(
                    select(WorkflowRunQueue)
                    .where(
                        WorkflowRunQueue.status == QUEUE_STATUS_LEASED,
                        WorkflowRunQueue.lease_expires_at.is_not(None),
                        WorkflowRunQueue.lease_expires_at < now,
                    )
                    .limit(max(1, limit))
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        return list(rows)

    async def expired_waits(self, *, now: datetime | None = None, limit: int = 50) -> list[WorkflowRunQueue]:
        """等待到期巡检候选（03-5）：queued 且 ``wake_at`` 已到——到期未批准的等待行
        （是否为审批等待由调用方按 workflow_runs 判定；跨工作区——收割器口径）。"""
        now = now or datetime.now(UTC)
        rows = (
            (
                await self._session.execute(
                    select(WorkflowRunQueue)
                    .where(
                        WorkflowRunQueue.status == QUEUE_STATUS_QUEUED,
                        WorkflowRunQueue.wake_at.is_not(None),
                        WorkflowRunQueue.wake_at < now,
                    )
                    .order_by(WorkflowRunQueue.wake_at.asc())
                    .limit(max(1, limit))
                )
            )
            .scalars()
            .all()
        )
        return list(rows)

    async def count_by_status(self, *, workspace_id: str | None = None) -> dict[str, int]:
        conditions = [WorkflowRunQueue.workspace_id == workspace_id] if workspace_id else []
        rows = (
            await self._session.execute(
                select(WorkflowRunQueue.status, func.count())
                .where(*conditions)
                .group_by(WorkflowRunQueue.status)
            )
        ).all()
        return {status: int(count) for status, count in rows}

    # ------------------------------------------------------------------ 内部

    async def _get_tenant_checked(
        self, run_id: str, workspace_id: str, *, for_update: bool = False
    ) -> WorkflowRunQueue | None:
        stmt = select(WorkflowRunQueue).where(
            WorkflowRunQueue.run_id == run_id,
            WorkflowRunQueue.workspace_id == workspace_id,
        )
        if for_update:
            # populate_existing：行锁读必须刷新身份映射里的旧属性。调用方常「先无锁读判
            # 合法、再行锁读受理」——不刷新则认领恰在两次读之间提交时仍按旧状态分支。
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return row

    async def _notify(self, event: str, row: WorkflowRunQueue) -> None:
        """事务内 ``pg_notify``（03-4）：NOTIFY 是事务性的——commit 后才送达、
        回滚不送达；worker 侧 LISTEN 失败只是退回轮询，不影响本事务。"""
        payload = json.dumps(
            {
                "event": event,
                # 标识列定长有界（各 ≤128 字符），载荷远低于 NOTIFY 的 8000 字节上限
                "runId": str(row.run_id)[:128],
                "workspaceId": str(row.workspace_id)[:128],
                "status": row.status,
                "attempt": row.attempt,
            },
            ensure_ascii=False,
            default=str,
        )
        # 参数绑定在语句对象上（单参 execute），与既有调用约定一致
        await self._session.execute(
            text("SELECT pg_notify(:channel, :payload)").bindparams(channel=NOTIFY_CHANNEL, payload=payload)
        )

    @staticmethod
    def _assert_fencing(row: WorkflowRunQueue, fencing_token: int) -> None:
        if int(row.fencing_token) != int(fencing_token):
            # 拒绝事件入日志（03-4 AC4）：可按 run_id 检索旧 worker 的越权提交
            logger.warning(
                "Fencing rejected (stale worker submit denied): run=%s owner=%s held_token=%s current_token=%s",
                row.run_id,
                row.lease_owner,
                fencing_token,
                row.fencing_token,
            )
            raise QueueStatusError(
                f"fencing 校验失败：持有令牌 {fencing_token} != 当前令牌 {row.fencing_token}"
                "（旧 worker 提交被拒）"
            )

    @staticmethod
    def _assert_transition(row: WorkflowRunQueue, target: str) -> None:
        if not row.can_transition_to(target):
            logger.warning(
                "Queue transition rejected: run=%s status=%s target=%s allowed=%s",
                row.run_id,
                row.status,
                target,
                list(QUEUE_STATUS_TRANSITIONS.get(row.status, ())),
            )
            raise QueueStatusError(
                f"队列状态迁移非法：{row.status} → {target}"
                f"（允许：{QUEUE_STATUS_TRANSITIONS[row.status]}）"
            )


__all__ = [
    "DEFAULT_CLAIM_BATCH",
    "DEFAULT_LEASE_TTL_SECONDS",
    "NOTIFY_CHANNEL",
    "QueueRecordMissingError",
    "QueueStatusError",
    "WorkflowRunQueueRepository",
]
