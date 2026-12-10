"""工作流持久队列 worker（V30-WP-03-2，v3.0）。

循环：claim（SKIP LOCKED+CAS，03-1 repo）→ 每 run 一个 asyncio 任务
（heartbeat 续租 + 取消检查 + 调既有执行器 ``run_workflow``）→ fencing
complete/cancel 收口。租约过期回收（requeue_on_lease_expiry）在每 tick 前置
巡检——worker 崩溃后的 run 由其他 worker（或重启后的自己）接管。

生命周期标志（03-4 完整检查点的前置接线）：执行前查 ``cancel_requested``
（置位即不入执行）；执行期取消经事件回调检查点协同（03-4 补全步骤间检查）。

运行方式：``python -m app.workers.workflow_worker``（compose workflow-worker
service 复用 backend 镜像）；``WORKFLOW_WORKER_INSTANCE_ID`` 可覆盖实例标识。
"""

from __future__ import annotations

import asyncio
import os
import uuid

from app.config import settings
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.repositories.workflow_run_queue_repository import (
    WorkflowRunQueueRepository,
)

logger = get_logger("worker.workflow")

INSTANCE_ID = os.environ.get("WORKFLOW_WORKER_INSTANCE_ID") or f"wfworker-{uuid.uuid4().hex[:10]}"

_HEARTBEAT_SECONDS = settings.workflow_worker_heartbeat_seconds
_LEASE_TTL_SECONDS = max(settings.workflow_worker_lease_ttl_seconds, _HEARTBEAT_SECONDS * 3)
_CLAIM_BATCH = settings.workflow_worker_claim_batch
_CONCURRENCY = settings.workflow_worker_concurrency


async def _heartbeat(run_id: str, workspace_id: str, stop: asyncio.Event) -> None:
    """租约心跳：仅 lease 持有者可续；续租失败（令牌/租约丢失）即中止执行任务。"""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=_HEARTBEAT_SECONDS)
            return
        except TimeoutError:
            pass
        try:
            async with session_factory.create_session() as session:
                repo = WorkflowRunQueueRepository(session)
                renewed = await repo.renew_lease(
                    run_id,
                    workspace_id=workspace_id,
                    lease_owner=INSTANCE_ID,
                    lease_ttl_seconds=_LEASE_TTL_SECONDS,
                )
                await session.commit()
            if renewed is None:
                logger.warning("Lease lost (renew denied), aborting run: run=%s", run_id)
                return
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Worker heartbeat failed: run=%s", run_id)


CANCEL_WATCH_SECONDS = 2.0


async def _cancel_watcher(run_id: str, workspace_id: str, task: asyncio.Task, stop: asyncio.Event) -> None:
    """执行期取消检查点（03-4 前置接线）：轮询 cancel_requested 标志，
    置位即 task.cancel——CancelledError 沿执行器传播（快照保留/slot 释放等
    既有取消语义全部生效）。任一实例的取消请求经 DB 标记跨实例传导。"""
    try:
        while not stop.is_set() and not task.done():
            await asyncio.sleep(CANCEL_WATCH_SECONDS)
            async with session_factory.create_session() as session:
                repo = WorkflowRunQueueRepository(session)
                row = await repo.get(run_id, workspace_id=workspace_id)
            if row is not None and row.cancel_requested:
                logger.info("Cancel observed, aborting workflow run: run=%s", run_id)
                task.cancel("user_cancelled")
                return
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Cancel watcher failed: run=%s", run_id)


async def _execute_claimed(run_id: str, workspace_id: str, payload: dict) -> None:
    """执行单个已认领 run：heartbeat + 取消 watcher + 既有执行器 + fencing 收口。"""
    from app.services import workflow_service

    # 取消检查（执行前）：置位即不入执行
    async with session_factory.create_session() as session:
        repo = WorkflowRunQueueRepository(session)
        row = await repo.get(run_id, workspace_id=workspace_id)
        if row is None or row.cancel_requested or row.status != "leased":
            logger.info("Run skipped (cancelled/not leased): run=%s status=%s", run_id, row.status if row else "?")
            return
        fencing_token = row.fencing_token
        lease_owner = row.lease_owner or INSTANCE_ID

    execution_task = asyncio.create_task(
        workflow_service.run_workflow(
            payload.get("workflowId") or "",
            str(payload.get("inputText") or ""),
            workspace_id=workspace_id,
            target_node_id=payload.get("targetNodeId") or None,
            input_variables=payload.get("inputVariables") or None,
            workflow_snapshot=payload.get("workflowSnapshot") or None,
            pinned_step_outputs=payload.get("pinnedStepOutputs") or None,
            actor_user_id=payload.get("actorUserId"),
            invocation_source=str(payload.get("invocationSource") or "queued"),
            run_id=run_id,
        )
    )
    stop = asyncio.Event()
    heartbeat = asyncio.create_task(_heartbeat(run_id, workspace_id, stop))
    watcher = asyncio.create_task(
        _cancel_watcher(run_id, workspace_id, execution_task, stop)
    )
    cancelled_by_watch = False
    try:
        await execution_task
    except asyncio.CancelledError:
        # watcher 触发的协作中止：队列态落 cancelled（fencing 校验下只写一次）
        cancelled_by_watch = True
        logger.info("Workflow run execution cancelled: run=%s", run_id)
    except Exception:
        logger.exception("Workflow run failed in worker: run=%s", run_id)
    finally:
        stop.set()
        heartbeat.cancel()
        watcher.cancel()
        for side_task in (heartbeat, watcher):
            try:
                await side_task
            except (asyncio.CancelledError, Exception):
                pass

    async with session_factory.create_session() as session:
        repo = WorkflowRunQueueRepository(session)
        try:
            if cancelled_by_watch:
                await repo.cancel(
                    run_id,
                    workspace_id=workspace_id,
                    lease_owner=lease_owner,
                    fencing_token=fencing_token,
                )
            else:
                # 队列调度态的 completed 只表示「这轮认领已收口」——运行失败
                # 已在 workflow_runs 记 failed（执行态与调度态职责分离）
                await repo.complete(
                    run_id,
                    workspace_id=workspace_id,
                    lease_owner=lease_owner,
                    fencing_token=fencing_token,
                )
            await session.commit()
        except Exception as exc:
            logger.exception("Queue finalize failed (fencing/status): run=%s", run_id)
            await session.rollback()


async def run_worker_tick() -> int:
    """单轮：租约过期回收 → 认领 → 有界并发执行。"""
    async with session_factory.create_session() as session:
        repo = WorkflowRunQueueRepository(session)
        expired = await repo.expired_leases(limit=20)
        for row in expired:
            if row.workspace_id:
                await repo.requeue_on_lease_expiry(row.run_id, workspace_id=row.workspace_id, reason="lease expired")
        await session.commit()
        if expired:
            logger.warning("Requeued expired leases: count=%d", len(expired))

        claimed = await repo.claim(
            lease_owner=INSTANCE_ID, lease_ttl_seconds=_LEASE_TTL_SECONDS, limit=_CLAIM_BATCH
        )
        await session.commit()
    if not claimed:
        return 0
    semaphore = asyncio.Semaphore(_CONCURRENCY)

    async def _bounded(row) -> None:
        async with semaphore:
            await _execute_claimed(row.run_id, row.workspace_id, dict(row.payload or {}))

    await asyncio.gather(*(_bounded(row) for row in claimed))
    return len(claimed)


async def workflow_worker_loop(poll_seconds: float = 3.0) -> None:
    """worker 主循环：周期认领执行（多实例安全：SKIP LOCKED 互斥）。"""
    logger.info(
        "Workflow queue worker started: instance=%s leaseTtl=%ss heartbeat=%ss concurrency=%d",
        INSTANCE_ID, _LEASE_TTL_SECONDS, _HEARTBEAT_SECONDS, _CONCURRENCY,
    )
    while True:
        try:
            await run_worker_tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Workflow worker tick failed")
        await asyncio.sleep(poll_seconds)


def main() -> None:
    asyncio.run(workflow_worker_loop())


if __name__ == "__main__":
    main()
