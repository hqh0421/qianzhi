"""工作流运行队列仓库（V30-WP-03-1，v3.0）。

状态机强制（`QUEUE_STATUS_TRANSITIONS`）：合法迁移放行、非法迁移抛
`QueueStatusError`。认领语义与内核准入票据/触发域执行器同款真实门禁模式：

* **claim**：``FOR UPDATE SKIP LOCKED`` 候选 + ``status='queued'`` 条件更新
  （CAS）——两连接并发认领同一 run 只有一方成功（AC3）；
* **fencing**：认领时 ``fencing_token = COALESCE(max, 0) + 1``（per run 单调
  递增），旧 worker 提交按令牌校验被拒（03-4 接入提交路径）；
* **租约过期回收**：``leased`` 且 ``lease_expires_at < now()`` → 回 queued
  （attempt+1），其他 worker 可重新认领；
* **租户隔离**：除入队外全部读写带 ``workspace_id`` 条件（AC4——租户 B
  不能读取/续租/取消租户 A 的队列记录）。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from app.libs.logging import get_logger
from app.models.workflow_run_queue import (
    QUEUE_STATUS_CANCELLED,
    QUEUE_STATUS_COMPLETED,
    QUEUE_STATUS_EXPIRED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_QUEUED,
    QUEUE_STATUS_TRANSITIONS,
    WorkflowRunQueue,
)

logger = get_logger("repo.workflow_run_queue")

#: 默认租约 TTL 与认领批量（03-2 worker 心跳续租覆盖生产参数）
DEFAULT_LEASE_TTL_SECONDS = 90
DEFAULT_CLAIM_BATCH = 5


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
        now = datetime.now(UTC)
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None or row.lease_owner != lease_owner or row.status != QUEUE_STATUS_LEASED:
            return None
        row.lease_expires_at = now + timedelta(seconds=lease_ttl_seconds)
        await self._session.flush()
        return row

    # ------------------------------------------------------------ 生命周期标志

    async def request_cancel(self, run_id: str, *, workspace_id: str) -> WorkflowRunQueue | None:
        """取消请求落库（03-4）：queued 直接终态；leased 标志位待 worker 检查点消费。"""
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None:
            return None
        if row.status == QUEUE_STATUS_QUEUED:
            row.status = QUEUE_STATUS_CANCELLED
            row.cancel_requested = True
            await self._session.flush()
        elif row.status == QUEUE_STATUS_LEASED:
            row.cancel_requested = True
            await self._session.flush()
        return row

    async def request_pause(self, run_id: str, *, workspace_id: str) -> WorkflowRunQueue | None:
        """暂停请求落库（03-4）：标志位，worker 在安全点落 checkpoint 后回 queued。"""
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None or row.status != QUEUE_STATUS_LEASED:
            return row
        row.pause_requested = True
        await self._session.flush()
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

    async def requeue_on_lease_expiry(
        self, run_id: str, *, workspace_id: str, reason: str = ""
    ) -> WorkflowRunQueue | None:
        """租约过期回收（worker 巡检/03-3 续跑）：leased → queued（attempt+1）。"""
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None:
            return None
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
        self, run_id: str, *, workspace_id: str, fencing_token: int, reason: str = ""
    ) -> WorkflowRunQueue | None:
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        self._assert_transition(row, QUEUE_STATUS_EXPIRED)
        row.status = QUEUE_STATUS_EXPIRED
        row.lease_owner = None
        row.lease_expires_at = None
        if reason:
            row.last_error = reason[:2000]
        await self._session.flush()
        return row

    async def set_wake_at(
        self, run_id: str, *, workspace_id: str, lease_owner: str, fencing_token: int, wake_at: datetime
    ) -> WorkflowRunQueue | None:
        """durable wait（03-5）：审批/定时等待落 wake_at 后回 queued 释放 worker。"""
        row = await self._get_tenant_checked(run_id, workspace_id)
        if row is None:
            return None
        self._assert_fencing(row, fencing_token)
        self._assert_transition(row, QUEUE_STATUS_QUEUED)
        row.status = QUEUE_STATUS_QUEUED
        row.wake_at = wake_at
        row.lease_owner = None
        row.lease_expires_at = None
        await self._session.flush()
        return row

    # ------------------------------------------------------------------ 查询

    async def get(self, run_id: str, *, workspace_id: str) -> WorkflowRunQueue | None:
        return await self._get_tenant_checked(run_id, workspace_id)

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

    async def _get_tenant_checked(self, run_id: str, workspace_id: str) -> WorkflowRunQueue | None:
        row = (
            await self._session.execute(
                select(WorkflowRunQueue).where(
                    WorkflowRunQueue.run_id == run_id,
                    WorkflowRunQueue.workspace_id == workspace_id,
                )
            )
        ).scalar_one_or_none()
        return row

    @staticmethod
    def _assert_fencing(row: WorkflowRunQueue, fencing_token: int) -> None:
        if int(row.fencing_token) != int(fencing_token):
            raise QueueStatusError(
                f"fencing 校验失败：持有令牌 {fencing_token} != 当前令牌 {row.fencing_token}"
                "（旧 worker 提交被拒）"
            )

    @staticmethod
    def _assert_transition(row: WorkflowRunQueue, target: str) -> None:
        if not row.can_transition_to(target):
            raise QueueStatusError(
                f"队列状态迁移非法：{row.status} → {target}"
                f"（允许：{QUEUE_STATUS_TRANSITIONS[row.status]}）"
            )


__all__ = [
    "DEFAULT_CLAIM_BATCH",
    "DEFAULT_LEASE_TTL_SECONDS",
    "QueueRecordMissingError",
    "QueueStatusError",
    "WorkflowRunQueueRepository",
]
