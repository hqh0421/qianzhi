"""工作流持久队列 worker（V30-WP-03-2 骨架 + 03-4 跨实例 lifecycle，v3.0）。

循环：claim（SKIP LOCKED+CAS，03-1 repo）→ 每 run 一个 asyncio task
（heartbeat 续租 + 取消/暂停 watcher + 既有执行器 ``run_workflow``）→ fencing
complete/cancel/pause 收口。租约过期回收（requeue_on_lease_expiry）在每 tick 前置
巡检——worker 崩溃后的 run 由其他 worker（或重启后的自己）接管。

跨实例 lifecycle（V30-WP-03-4）——任一实例把请求落库，持有租约的实例消费：

* **取消**：``request_cancel``（queued 行请求时即终态；leased 行置标志）→
  watcher 2s 轮询读到即 ``task.cancel`` → 协作中止 → fencing ``repo.cancel``
  + run 行 cancelled（终态只写一次）；
* **暂停**：``request_pause``（queued 行请求时即 paused；leased 行置标志）→
  watcher 中止执行 → 从活动运行快照取续跑基准（已完成步骤不重跑）→ fencing
  ``repo.pause``（租约释放、基准入 ``payload["resume"]``）+ run 行 paused；
  ``resume`` 回 queued 后任一 worker 认领，经 ``run_workflow(resume_checkpoint=...)``
  走引擎既有 checkpoint 续跑入口；
* **即时唤醒**：repo 在事务内 ``pg_notify``，本进程 LISTEN
  （``queue_notify_listener``）收到即唤醒主循环；监听不可用时静默退回纯轮询
  （watcher 的 2s 轮询始终保留为兜底）。

执行器接线（与 API inprocess 路径同款）：认领后带 DB 会话 + 模型配置调用
``run_workflow``，引擎尾部 update-or-create 复用入队建的 run 行、由 worker 提交。
run 行终态与队列收口同步落同一事务：取消 → cancelled、暂停 → paused、执行器抛
异常（未到引擎尾部持久化）→ failed；队列侧 completed 只表示「本轮认领已收口」。

运行方式：``python -m app.workers.workflow_worker``（compose workflow-worker
service 复用 backend 镜像）；``WORKFLOW_WORKER_INSTANCE_ID`` 可覆盖实例标识。
"""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass

from app.config import settings
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.repositories.workflow_run_queue_repository import (
    WorkflowRunQueueRepository,
)
from app.workers.queue_notify_listener import QueueNotifyListener, get_queue_notify_listener

logger = get_logger("worker.workflow")

INSTANCE_ID = os.environ.get("WORKFLOW_WORKER_INSTANCE_ID") or f"wfworker-{uuid.uuid4().hex[:10]}"

_HEARTBEAT_SECONDS = settings.workflow_worker_heartbeat_seconds
_LEASE_TTL_SECONDS = max(settings.workflow_worker_lease_ttl_seconds, _HEARTBEAT_SECONDS * 3)
_CLAIM_BATCH = settings.workflow_worker_claim_batch
_CONCURRENCY = settings.workflow_worker_concurrency

#: 取消/暂停标志的轮询间隔（兜底；pg_notify 只加速主循环认领，不改这里）
CANCEL_WATCH_SECONDS = 2.0
PAUSE_WATCH_SECONDS = 2.0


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


@dataclass
class AbortSignal:
    """watcher → 收口的原因标志（区分「取消中止」与「暂停中止」）：取消是终态，优先于暂停。"""

    cancel: bool = False
    pause: bool = False


async def _cancel_watcher(
    run_id: str,
    workspace_id: str,
    task: asyncio.Task,
    stop: asyncio.Event,
    signal: AbortSignal | None = None,
) -> None:
    """执行期取消检查点：轮询 cancel_requested 标志，置位即 task.cancel——
    CancelledError 沿执行器传播（快照保留/slot 释放等既有取消语义全部生效）。
    任一实例的取消请求经 DB 标记跨实例传导（≤ 轮询间隔 + 执行点）。"""
    try:
        while not stop.is_set() and not task.done():
            await asyncio.sleep(CANCEL_WATCH_SECONDS)
            async with session_factory.create_session() as session:
                repo = WorkflowRunQueueRepository(session)
                row = await repo.get(run_id, workspace_id=workspace_id)
            if row is not None and row.cancel_requested:
                if signal is not None:
                    signal.cancel = True
                logger.info("Cancel observed, aborting workflow run: run=%s", run_id)
                task.cancel("user_cancelled")
                return
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Cancel watcher failed: run=%s", run_id)


async def _pause_watcher(
    run_id: str,
    workspace_id: str,
    task: asyncio.Task,
    stop: asyncio.Event,
    signal: AbortSignal | None = None,
) -> None:
    """执行期暂停检查点（03-4 durable pause）：轮询 pause_requested 标志，置位即
    协作中止——中止点 = 最近步骤边界（快照即该边界的状态，进行中的一步恢复后
    重跑）。续跑基准的捕获与落库在 ``_finalize_pause`` 收口。取消已触发时让位
    （终态优先）。"""
    try:
        while not stop.is_set() and not task.done():
            await asyncio.sleep(PAUSE_WATCH_SECONDS)
            async with session_factory.create_session() as session:
                repo = WorkflowRunQueueRepository(session)
                row = await repo.get(run_id, workspace_id=workspace_id)
            if row is not None and row.pause_requested:
                if signal is not None and signal.cancel:
                    return
                if signal is not None:
                    signal.pause = True
                logger.info("Pause observed, suspending workflow run: run=%s", run_id)
                task.cancel("user_paused")
                return
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Pause watcher failed: run=%s", run_id)


@dataclass
class _Claim:
    """一次已认领 run 的收口上下文（worker 持租约期间不变）。"""

    run_id: str
    workspace_id: str
    workflow_id: str
    payload: dict
    lease_owner: str
    fencing_token: int


async def _load_model_config(session, workspace_id: str):
    """模型配置读取（与 API inprocess 路径同款）：读不到返回 None（mock 模式），不阻断执行。"""
    from app.services.model_service import ModelConfigService

    try:
        return await ModelConfigService(session).get_config(workspace_id)
    except Exception as error:
        logger.warning("Worker model config unavailable (mock mode): run_workspace=%s err=%s", workspace_id, error)
        try:
            await session.rollback()
        except Exception:
            pass
        return None


async def _invoke_executor(claim: _Claim, resume_checkpoint: dict | None) -> dict:
    """既有执行器入口（03-2）：与 API inprocess 路径同款接线——DB 会话 + 模型配置，
    引擎尾部 update-or-create 复用入队建的 run 行。续跑（队列 payload 带 resume
    基准）经 ``resume_checkpoint`` 走引擎既有 checkpoint 续跑路径。"""
    from app.services import workflow_service

    async with session_factory.create_session() as session:
        model_config = await _load_model_config(session, claim.workspace_id)
        result = await workflow_service.run_workflow(
            claim.workflow_id,
            str(claim.payload.get("inputText") or ""),
            workspace_id=claim.workspace_id,
            model_config=model_config,
            session=session,
            target_node_id=claim.payload.get("targetNodeId") or None,
            input_variables=claim.payload.get("inputVariables") or None,
            workflow_snapshot=claim.payload.get("workflowSnapshot") or None,
            pinned_step_outputs=claim.payload.get("pinnedStepOutputs") or None,
            actor_user_id=claim.payload.get("actorUserId"),
            resume_checkpoint=resume_checkpoint,
            invocation_source=str(claim.payload.get("invocationSource") or "queued"),
            run_id=claim.run_id,
        )
        # 引擎尾部 update-or-create 只 flush 不提交（API 路径同样由调用方 commit）
        await session.commit()
        return result


async def _finalize_cancel(session, repo: WorkflowRunQueueRepository, claim: _Claim) -> None:
    """取消收口（调用方事务，fencing）：队列 cancelled 终态（只写一次）+ run 行
    cancelled。令牌/状态校验失败即抛出——调用方整体回滚，旧 worker 不得写入。"""
    from app.services import workflow_service

    await repo.cancel(
        claim.run_id,
        workspace_id=claim.workspace_id,
        lease_owner=claim.lease_owner,
        fencing_token=claim.fencing_token,
    )
    await workflow_service.record_cancelled_workflow_run(
        session=session,
        run_id=claim.run_id,
        workflow_id=claim.workflow_id,
        workspace_id=claim.workspace_id,
        input_text=str(claim.payload.get("inputText") or ""),
        actor_user_id=claim.payload.get("actorUserId"),
        reason="user_cancelled",
        update_existing=True,
    )


async def _finalize_pause(
    session,
    repo: WorkflowRunQueueRepository,
    claim: _Claim,
    snapshot: dict | None = None,
) -> None:
    """暂停收口（03-4，调用方事务，fencing）：fenced ``repo.pause``（租约释放、
    续跑基准入 ``payload["resume"]``）+ run 行置 paused。

    * 基准取自活动运行快照（引擎在每个步骤边界刷新的既有机制）——已完成步骤
      不重跑；快照缺失即空基准（恢复从头执行）；
    * fencing/状态校验失败由调用方整体回滚：行保持 leased + pause_requested，
      租约到期回收后被重新认领，执行前检查再次进入暂停收口（自愈，不丢暂停意图）。
    """
    from app.services import workflow_service

    resume_checkpoint = workflow_service.build_resume_checkpoint(
        claim.run_id, snapshot, reason="user_paused"
    )
    await repo.pause(
        claim.run_id,
        workspace_id=claim.workspace_id,
        lease_owner=claim.lease_owner,
        fencing_token=claim.fencing_token,
        resume_hint=resume_checkpoint,
    )
    await workflow_service.record_workflow_run_paused(
        session=session,
        run_id=claim.run_id,
        workspace_id=claim.workspace_id,
        resume_checkpoint=resume_checkpoint,
        input_text=str(claim.payload.get("inputText") or ""),
        actor_user_id=claim.payload.get("actorUserId"),
        invocation_source=str(claim.payload.get("invocationSource") or "queued"),
    )
    logger.info(
        "Workflow run paused (durable): run=%s completedSteps=%s nextIndex=%s",
        claim.run_id,
        len(resume_checkpoint["steps"]),
        resume_checkpoint["nextIndex"],
    )


async def _finalize(
    session,
    repo: WorkflowRunQueueRepository,
    claim: _Claim,
    outcome: str,
    error: str = "",
) -> None:
    """收口落库（单事务）：paused / cancelled / completed / failed 互斥，失败整体回滚。

    ``failed`` = 执行器抛异常、未到引擎尾部持久化——队列仍按「本轮认领已收口」记
    completed，run 行落 failed（否则 GET 永久停在 queued）。"""
    from app.services import workflow_service

    try:
        if outcome == "paused":
            # 行锁读判取消优先：收口窗口内到达的取消（终态）盖过暂停；锁持有到提交，
            # 并发的取消请求要么先于本读提交（此处可见），要么提交后读到 paused 被拒
            row = await repo.get(claim.run_id, workspace_id=claim.workspace_id, for_update=True)
            if row is not None and row.cancel_requested:
                logger.info("Cancel supersedes pending pause: run=%s", claim.run_id)
                await _finalize_cancel(session, repo, claim)
            else:
                # 基准取自快照：中止点 = 最近步骤边界
                snapshot = workflow_service.take_active_run_snapshot(claim.run_id)
                await _finalize_pause(session, repo, claim, snapshot=snapshot)
        elif outcome == "cancelled":
            await _finalize_cancel(session, repo, claim)
        else:
            # 队列调度态的 completed 只表示「这轮认领已收口」——运行成败在
            # workflow_runs（执行态与调度态职责分离）
            await repo.complete(
                claim.run_id,
                workspace_id=claim.workspace_id,
                lease_owner=claim.lease_owner,
                fencing_token=claim.fencing_token,
            )
            workflow_service.take_active_run_snapshot(claim.run_id)
            if outcome == "failed":
                await workflow_service.record_workflow_run_failure(
                    session=session, run_id=claim.run_id, workspace_id=claim.workspace_id, error=error
                )
        await session.commit()
    except Exception:
        logger.exception("Queue finalize failed (fencing/status): run=%s outcome=%s", claim.run_id, outcome)
        await session.rollback()


async def _execute_claimed(run_id: str, workspace_id: str, payload: dict, *, workflow_id: str | None = None) -> None:
    """执行单个已认领 run：heartbeat + 取消/暂停 watcher + 既有执行器 + fencing 收口。"""
    # 执行前检查：行已不属于本次认领则不动；取消/暂停标志置位即不入执行、直接收口
    async with session_factory.create_session() as session:
        repo = WorkflowRunQueueRepository(session)
        row = await repo.get(run_id, workspace_id=workspace_id)
        if row is None or row.status != "leased":
            logger.info("Run skipped (not leased): run=%s status=%s", run_id, row.status if row else "?")
            return
        claim = _Claim(
            run_id=run_id,
            workspace_id=workspace_id,
            workflow_id=workflow_id or str(payload.get("workflowId") or ""),
            payload=payload,
            lease_owner=row.lease_owner or INSTANCE_ID,
            fencing_token=row.fencing_token,
        )
        if row.cancel_requested:
            await _finalize(session, repo, claim, "cancelled")
            return
        if row.pause_requested:
            # 尚未执行即暂停：空基准直暂停（恢复从头执行）
            await _finalize(session, repo, claim, "paused")
            return

    signal = AbortSignal()
    execution_task = asyncio.create_task(_invoke_executor(claim, payload.get("resume") or None))
    stop = asyncio.Event()
    heartbeat = asyncio.create_task(_heartbeat(run_id, workspace_id, stop))
    watcher = asyncio.create_task(_cancel_watcher(run_id, workspace_id, execution_task, stop, signal))
    pause_watcher = asyncio.create_task(_pause_watcher(run_id, workspace_id, execution_task, stop, signal))
    outcome = "completed"
    failure = ""
    try:
        await execution_task
    except asyncio.CancelledError:
        # watcher 触发的协作中止：按原因标志区分暂停/取消收口
        if signal.pause and not signal.cancel:
            outcome = "paused"
            logger.info("Workflow run execution paused: run=%s", run_id)
        else:
            outcome = "cancelled"
            logger.info("Workflow run execution cancelled: run=%s", run_id)
    except Exception as error:
        # 未到引擎尾部持久化的异常（流程不存在/校验失败等）：队列按「本轮认领已收口」
        # 记 completed，run 行落 failed
        outcome = "failed"
        failure = f"{type(error).__name__}: {error}"
        logger.exception("Workflow run failed in worker: run=%s", run_id)
    finally:
        stop.set()
        for side_task in (heartbeat, watcher, pause_watcher):
            side_task.cancel()
        for side_task in (heartbeat, watcher, pause_watcher):
            try:
                await side_task
            except (asyncio.CancelledError, Exception):
                pass

    async with session_factory.create_session() as session:
        repo = WorkflowRunQueueRepository(session)
        await _finalize(session, repo, claim, outcome, error=failure)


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
            await _execute_claimed(
                row.run_id, row.workspace_id, dict(row.payload or {}), workflow_id=row.workflow_id
            )

    await asyncio.gather(*(_bounded(row) for row in claimed))
    return len(claimed)


async def _idle(poll_seconds: float, listener: QueueNotifyListener | None) -> None:
    """轮询间隔等待：默认 poll_seconds；收到 pg_notify 即时醒来（监听不可用 = 纯轮询）。"""
    if listener is None:
        await asyncio.sleep(poll_seconds)
        return
    try:
        await asyncio.wait_for(listener.wait_wake(), timeout=poll_seconds)
    except TimeoutError:
        pass
    except Exception:
        logger.exception("Queue notify wake wait failed (polling fallback)")
    finally:
        listener.clear_wake()


async def workflow_worker_loop(poll_seconds: float = 3.0) -> None:
    """worker 主循环：周期认领执行（多实例安全：SKIP LOCKED 互斥）。

    pg_notify 监听（03-4）只加速认领——建连/断线/库不可用一律降级为纯轮询，
    监听任务自身的异常不传导到主循环。
    """
    logger.info(
        "Workflow queue worker started: instance=%s leaseTtl=%ss heartbeat=%ss concurrency=%d",
        INSTANCE_ID, _LEASE_TTL_SECONDS, _HEARTBEAT_SECONDS, _CONCURRENCY,
    )
    listener: QueueNotifyListener | None = None
    listener_task: asyncio.Task | None = None
    try:
        listener = get_queue_notify_listener()
        listener_task = asyncio.create_task(listener.run())
    except Exception:
        logger.exception("Queue notify listener start failed (polling fallback)")
        listener = None
    try:
        while True:
            try:
                await run_worker_tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Workflow worker tick failed")
            await _idle(poll_seconds, listener)
    finally:
        if listener is not None:
            try:
                await listener.stop()
            except Exception:
                logger.exception("Queue notify listener stop failed")
        if listener_task is not None:
            listener_task.cancel()
            try:
                await listener_task
            except (asyncio.CancelledError, Exception):
                pass


def main() -> None:
    asyncio.run(workflow_worker_loop())


if __name__ == "__main__":
    main()
