"""常驻任务触发执行（模块 17）+ 持久队列执行底座（03，v3.0）。

顺序遵循 PRD §6：守卫（启用/状态/频率，FR-6）→ 运行记录（FR-9）→
执行（workflow 走 run_workflow、agent 走 execute_agent_chat——触发只是新入口，
执行复用统一 Core 的权限/审批/Trace）→ 结果与熔断回写（FR-7）。

**v3.0 03 三件套（"被钉住的计划"执行底座）**：
* **持久队列**：run 表即队列——投递建 ``queued`` 行（持久化），执行器
  ``claim_queued_runs_once`` 以 CAS 认领（queued→running+执行租约）。
  API/worker 重启后 queued 仍在库、任何实例继续认领——**重启不丢在途任务**；
  cron 的「推进 next_run_at」与「投递 run」合并同事务——claim 与投递之间
  无丢失窗口。执行租约（TTL+心跳）解决认领后的实例失联：租约过期由收割器
  如实标 ``interrupted``（agent 目标可经会话接管续跑，不静默卡死）。
* **跨实例 lifecycle**：取消/暂停写 DB 终态标记，执行侧 watcher 轮询读到
  即协作中止（CancelledError 传播穿 workflow/agent 会话）——任实例取消，
  其余实例的执行同步停机。
* **durable approval**：审批等待不占进程——agent 会话挂起表持久化（既有），
  触发 run 以 ``waiting_approval`` 终态落库并携带 conversationId（FR-11
  接管=打开该会话继续对话），批准后经同一会话继续。

预算语义（FR-4）：cron 到期与事件入站在本入口汇聚；agent 路径将预算中的
max_steps 注入 AgentChatRequest（平台硬上限 20 步）；token/时长/工具调用
维度的确定性终止随有界执行包装器落地。幂等（FR-5）：cron 由到期 claim 防重，
webhook 重复投递的去重随 FR-2b 在本入口前挂接。
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.agent_trigger import (
    TRIGGER_STATUS_ACTIVE,
    TRIGGER_STATUS_CIRCUIT_OPEN,
    AgentTrigger,
    AgentTriggerRun,
)
from app.services.workflow_schedule_service import calculate_next_run

logger = get_logger("service.trigger_execution")

# FR-7：连续 N 次失败自动暂停该 Trigger 并通知 owner（审计 + 面板可见）。
TRIGGER_CIRCUIT_THRESHOLD = 3
RUN_HISTORY_LIMIT = 10
AGENT_MAX_STEPS_CEILING = 20  # AgentChatRequest 合法上限
# FR-6：工作区常驻运行并发配额（期一固定值；脏 running 行按 1 小时新鲜度界外不计）
WORKSPACE_RUNNING_LIMIT = 20
RUNNING_FRESHNESS_SECONDS = 3600

# 03 持久队列执行底座参数：执行租约 TTL 与心跳、取消轮询、认领批量、并发上限。
EXECUTION_LEASE_TTL_SECONDS = 90
EXECUTION_LEASE_HEARTBEAT_SECONDS = 30
CANCEL_WATCH_SECONDS = 3
EXECUTOR_CLAIM_BATCH = 5
EXECUTOR_CONCURRENCY = 8

#: 本实例标识（进程级）：执行租约 owner，收割器据此判定失联。
_INSTANCE_ID = uuid.uuid4().hex[:16]

#: 执行器唤醒事件（fire 投递后立即 tick，降低本机执行延迟；多实例各持己份）。
_executor_wake = asyncio.Event()


def executor_instance_id() -> str:
    return _INSTANCE_ID


def _filter_mismatch(event_filter: dict, payload: dict) -> str | None:
    """FR-3 过滤语义：顶层键等值匹配，期望值为列表时按成员匹配（任一命中即通过）。

    返回第一个不满足的键；空过滤视为全通过。
    """
    for key, expected in (event_filter or {}).items():
        actual = (payload or {}).get(key)
        if isinstance(expected, list):
            if actual not in expected:
                return key
        elif actual != expected:
            return key
    return None


async def _preflight(
    session,
    trigger: AgentTrigger,
    *,
    now: datetime,
    event_payload: dict | None,
    dedup_key: str | None,
) -> str | None:
    """投递前置守卫（FR-6 并发/频率 + FR-3 过滤 + FR-5 幂等）。None=通过，否则 skip 原因。"""
    if (
        trigger.min_interval_seconds
        and trigger.last_run_at
        and now - trigger.last_run_at < timedelta(seconds=trigger.min_interval_seconds)
    ):
        # FR-6：单 Trigger 最小间隔
        return "rate_limited"
    # FR-3：先过滤后唤醒——不满足条件直接丢弃计数，不产生任何模型调用（验收场景 6）
    if trigger.event_filter:
        mismatch = _filter_mismatch(trigger.event_filter, event_payload or {})
        if mismatch:
            trigger.filtered_count = (trigger.filtered_count or 0) + 1
            logger.info(
                "Trigger event filtered: trigger=%s field=%s filtered_count=%d",
                trigger.id,
                mismatch,
                trigger.filtered_count,
            )
            return f"filter_mismatch:{mismatch}"
    # FR-6：并发上限——单 Trigger max_concurrency + 工作区常驻运行配额
    now_fresh = now - timedelta(seconds=RUNNING_FRESHNESS_SECONDS)
    trigger_running = (
        await session.execute(
            select(func.count())
            .select_from(AgentTriggerRun)
            .where(
                AgentTriggerRun.trigger_id == trigger.id,
                AgentTriggerRun.status == "running",
                AgentTriggerRun.started_at >= now_fresh,
            )
        )
    ).scalar_one()
    if trigger_running >= max(1, trigger.max_concurrency):
        return "concurrency_limited"
    workspace_running = (
        await session.execute(
            select(func.count())
            .select_from(AgentTriggerRun)
            .where(
                AgentTriggerRun.workspace_id == trigger.workspace_id,
                AgentTriggerRun.status == "running",
                AgentTriggerRun.started_at >= now_fresh,
            )
        )
    ).scalar_one()
    if workspace_running >= WORKSPACE_RUNNING_LIMIT:
        return "workspace_quota_limited"
    if dedup_key and trigger.idempotency_window_seconds > 0:
        # FR-5：同键同窗口只执行一次——重复投递返回既有运行结果（验收场景 2）
        window_start = now - timedelta(seconds=trigger.idempotency_window_seconds)
        existing = (
            await session.execute(
                select(AgentTriggerRun)
                .where(
                    AgentTriggerRun.trigger_id == trigger.id,
                    AgentTriggerRun.dedup_key == dedup_key,
                    AgentTriggerRun.created_at >= window_start,
                )
                .order_by(AgentTriggerRun.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return f"idempotent_replay:{existing.id}:{existing.status}"
    return None


async def _enqueue_run(
    session,
    trigger: AgentTrigger,
    *,
    event_type: str | None,
    event_summary: str,
    event_payload: dict | None,
    dedup_key: str | None,
    now: datetime,
) -> AgentTriggerRun:
    """投递：建 queued 行（持久队列项）。认领时才置 running——重启后仍在库。"""
    run = AgentTriggerRun(
        id=str(uuid.uuid4()),
        trigger_id=trigger.id,
        workspace_id=trigger.workspace_id,
        trigger_type=trigger.trigger_type,
        event_type=event_type,
        event_summary=(event_summary or "")[:2000],
        input_snapshot=event_payload or trigger.input_mapping or {},
        dedup_key=dedup_key,
        status="queued",
        created_by=trigger.created_by,
    )
    session.add(run)
    return run


async def fire_trigger(
    trigger_id: str,
    *,
    source: str,
    event_type: str | None = None,
    event_summary: str = "",
    event_payload: dict | None = None,
    dedup_key: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """统一触发执行入口（PRD §6 主链）——v3.0 起投递进持久队列。

    前置守卫同步判定（skipped/duplicate/filtered 原样快速返回）；通过则投递
    queued run 并唤醒本机执行器。返回 {status, runId, reason}——queued 语义
    供调用方轮询 run 终态（list_runs / serialize_run）。
    """
    now = now or datetime.now(UTC)
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
        if trigger is None or not trigger.enabled or trigger.status != TRIGGER_STATUS_ACTIVE:
            return {"status": "skipped", "reason": "trigger_inactive"}
        skip_reason = await _preflight(
            session, trigger, now=now, event_payload=event_payload, dedup_key=dedup_key
        )
        if skip_reason is not None:
            if skip_reason.startswith("filter_mismatch:"):
                await session.commit()
                return {"status": "filtered", "reason": skip_reason}
            if skip_reason.startswith("idempotent_replay:"):
                _, run_id, run_status = skip_reason.split(":", 2)
                return {
                    "status": "duplicate",
                    "runId": run_id,
                    "reason": "idempotent_replay",
                    "result": run_status,
                }
            await session.commit()
            return {"status": "skipped", "reason": skip_reason}
        run = await _enqueue_run(
            session,
            trigger,
            event_type=event_type,
            event_summary=event_summary,
            event_payload=event_payload,
            dedup_key=dedup_key,
            now=now,
        )
        await session.commit()
        run_id = run.id
    _executor_wake.set()
    return {"status": "queued", "runId": run_id, "reason": "queued_for_execution"}


async def _execute_target(trigger: AgentTrigger, event_payload: dict | None) -> dict[str, Any]:
    """按目标类型执行：workflow → run_workflow；agent → execute_agent_chat。

    两个入口都接收 workspace 会话并复用既有权限/审批/Trace 语义
    （PRD §3.3：触发只是新入口，不另建 Runtime）。
    """
    budget = trigger.budget or {}
    max_steps = min(int(budget.get("max_steps") or 5), AGENT_MAX_STEPS_CEILING)
    duration_cap = int(budget.get("max_duration_seconds") or 0)

    async def _run() -> dict[str, Any]:
        async with session_factory.create_session() as session:
            if trigger.target_type == "workflow":
                from app.services import workflow_service
                from app.services.model_service import ModelConfigService

                config = await ModelConfigService(session).get_config(trigger.workspace_id)
                result = await workflow_service.run_workflow(
                    trigger.target_id,
                    "",
                    workspace_id=trigger.workspace_id,
                    model_config=config,
                    session=session,
                    input_variables=trigger.input_mapping or {},
                    actor_user_id=trigger.created_by,
                    invocation_source="agent_trigger",
                )
                return {
                    "status": result.get("status") or "succeeded",
                    "ref_type": "workflow_run",
                    "ref_id": result.get("id"),
                    "error": "",
                }
            from app.schemas.agent_chat import AgentChatRequest
            from app.services.agent_chat_service import execute_agent_chat
            from app.services.model_service import ModelConfigService

            config = await ModelConfigService(session).get_config(trigger.workspace_id)
            prompt = str((trigger.input_mapping or {}).get("prompt") or "请执行你的常驻任务。")
            request = AgentChatRequest(
                surface="workspace_agent",
                workspace_id=trigger.workspace_id,
                prompt=prompt[:5000],
                max_steps=max_steps,
                # FR-8/§7.5：常驻不构成免审批——显式声明审批闸门，
                # 命中敏感动作挂起等人工批准（不随 schema 缺省漂移）
                approval_mode="risk_only",
            )
            response = await execute_agent_chat(
                session,
                request,
                model_config=config,
                trusted_actor_id=trigger.created_by,
            )
            response_status = (getattr(response, "status", "") or "").lower()
            approval_requests = list(getattr(response, "approval_requests", []) or [])
            tool_calls = list(getattr(response, "tool_calls", []) or [])
            # FR-8：常驻不构成免审批——命中敏感动作挂起等审批（risk_only 缺省语义），
            # 挂起运行不计熔断失败，人工批准后经同一会话继续。
            if approval_requests or response_status in ("interrupted", "waiting_approval", "suspended"):
                return {
                    "status": "waiting_approval",
                    "ref_type": "agent_session",
                    "ref_id": getattr(response, "conversation_id", "") or "",
                    "error": "等待人工审批",
                    "cost": {"tool_calls": len(tool_calls)},
                }
            if response_status in ("succeeded", "completed", "success"):
                return {
                    "status": "succeeded",
                    "ref_type": "agent_session",
                    "ref_id": getattr(response, "conversation_id", "") or "",
                    "error": "",
                    "cost": {"tool_calls": len(tool_calls)},
                }
            return {
                "status": response_status or "failed",
                "ref_type": "agent_session",
                "ref_id": getattr(response, "conversation_id", "") or "",
                "error": "; ".join(getattr(response, "errors", []) or [])[:2000],
                "cost": {"tool_calls": len(tool_calls)},
            }

    if duration_cap > 0:
        # FR-4：时长预算确定性终止——触顶注明原因，不静默降级
        try:
            return await asyncio.wait_for(_run(), timeout=duration_cap)
        except (asyncio.TimeoutError, TimeoutError):
            return {
                "status": "budget_exhausted",
                "ref_type": None,
                "ref_id": None,
                "error": f"时长预算耗尽（max_duration_seconds={duration_cap}）",
            }
    return await _run()


async def _finalize_run(
    trigger_id: str,
    *,
    run_id: str,
    workspace_id: str,
    execution: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    """运行结果回写 + FR-7 熔断计数 + FR-10 预算阈值 + trigger 最近状态。

    终态 CAS 守卫（03 跨实例 lifecycle）：只允许 running → 终态——取消
    watcher 可能已先落 cancelled 终态，执行完成回写不得覆盖用户取消。
    """
    status = execution.get("status") or "failed"
    ok = status in ("succeeded", "completed", "success")
    budget_exhausted = status == "budget_exhausted"
    waiting_approval = status == "waiting_approval"
    error = (execution.get("error") or "")[:2000]
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
        run = await session.get(AgentTriggerRun, run_id, with_for_update=True)
        if run is None or run.workspace_id != workspace_id or run.trigger_id != trigger_id:
            return {"status": "failed", "runId": run_id, "reason": "record_missing"}
        if trigger is None:
            # 钉住计划形态（03 底座复用，v3.0）：trigger_id=`plan:<id>` 无 trigger
            # 行——只写 run 终态（熔断计数载体随计划治理后续登记）。
            if run.trigger_type == "pinned_plan":
                if run.status != "running":
                    return {"status": run.status, "runId": run_id, "reason": "already_terminal"}
                if ok:
                    run.status = "succeeded"
                elif budget_exhausted:
                    run.status = "budget_exhausted"
                elif waiting_approval:
                    run.status = "waiting_approval"
                else:
                    run.status = "failed"
                run.terminal_reason = error
                run.finished_at = datetime.now(UTC)
                run.run_ref_type = execution.get("ref_type")
                run.run_ref_id = execution.get("ref_id")
                if ok:
                    run.delivery_snapshot = execution.get("delivery_snapshot")
                if run.started_at:
                    run.cost = {
                        **(run.cost or {}),
                        **(execution.get("cost") or {}),
                        "duration_ms": int((run.finished_at - run.started_at).total_seconds() * 1000),
                    }
                await session.commit()
                return {"status": run.status, "runId": run_id, "reason": error}
            return {"status": "failed", "runId": run_id, "reason": "record_missing"}
        if run.status != "running":
            # 已被取消/收割（interrupted）——保留既有终态，不再覆盖
            logger.info(
                "Trigger run already terminal (%s), finalize skipped: run=%s",
                run.status,
                run_id,
            )
            return {"status": run.status, "runId": run_id, "reason": "already_terminal"}

        if ok:
            run.status = "succeeded"
            run.terminal_reason = ""
            trigger.consecutive_failures = 0
        elif waiting_approval:
            # FR-8：挂起等审批——不计熔断失败；批准后经同一会话继续（FR-11 接管入口）
            run.status = "waiting_approval"
            run.terminal_reason = error
        elif budget_exhausted:
            # FR-4：触顶终止如实注明原因——预算耗尽不是故障，不计入熔断失败
            run.status = "budget_exhausted"
            run.terminal_reason = error
        else:
            run.status = "failed"
            run.terminal_reason = error
            trigger.consecutive_failures = (trigger.consecutive_failures or 0) + 1
            if trigger.consecutive_failures >= TRIGGER_CIRCUIT_THRESHOLD:
                # FR-7：熔断自动暂停——保留失败原因与最后一次输入快照（run.input_snapshot）
                run.status = "failed"
                trigger.status = TRIGGER_STATUS_CIRCUIT_OPEN
                trigger.enabled = False
                trigger.paused_reason = f"circuit_opened_after_{trigger.consecutive_failures}_failures"
                trigger.circuit_paused_at = now
                trigger.circuit_last_error = error
                await _audit_circuit_opened(session, trigger=trigger, actor_id=trigger.created_by)
        run.finished_at = datetime.now(UTC)
        run.run_ref_type = execution.get("ref_type")
        run.run_ref_id = execution.get("ref_id")
        if run.started_at:
            run.cost = {
                **(run.cost or {}),
                **(execution.get("cost") or {}),
                "duration_ms": int((run.finished_at - run.started_at).total_seconds() * 1000),
            }
        # FR-10：月度预算阈值审计（80% 预警 / 100% 超限，精确越线各记一次）
        monthly = int((trigger.budget or {}).get("monthly_budget_runs") or 0)
        if monthly and run.status in ("succeeded", "failed", "budget_exhausted", "cancelled", "interrupted"):
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            month_runs = (
                await session.execute(
                    select(func.count())
                    .select_from(AgentTriggerRun)
                    .where(
                        AgentTriggerRun.trigger_id == trigger.id,
                        AgentTriggerRun.created_at >= month_start,
                        AgentTriggerRun.status.in_(
                            ("succeeded", "failed", "budget_exhausted", "cancelled", "interrupted")
                        ),
                    )
                )
            ).scalar_one()
            thresholds = {int(monthly * 0.8): 80, monthly: 100}
            if month_runs in thresholds:
                try:
                    from app.services.identity_service import append_audit_log

                    await append_audit_log(
                        session,
                        workspace_id=trigger.workspace_id,
                        actor_id=trigger.created_by,
                        action="trigger.budget_threshold",
                        resource_type="agent_trigger",
                        resource_id=trigger.id,
                        metadata={
                            "level": thresholds[month_runs],
                            "month_runs": month_runs,
                            "monthly_budget_runs": monthly,
                        },
                    )
                except Exception:
                    logger.exception("Failed to append budget threshold audit: trigger=%s", trigger.id)

        trigger.last_run_at = now
        trigger.last_run_id = run.run_ref_id or run.id
        trigger.last_status = run.status
        trigger.last_error = error
        trigger.recent_runs = (
            [
                {
                    "runId": run.id,
                    "status": run.status,
                    "triggeredAt": now.isoformat(),
                    "error": error,
                }
            ]
            + list(trigger.recent_runs or [])
        )[:RUN_HISTORY_LIMIT]
        await session.commit()
        if not ok:
            logger.warning(
                "Trigger run failed: trigger=%s run=%s failures=%d error=%s",
                trigger_id,
                run_id,
                trigger.consecutive_failures,
                error[:200],
            )
        return {"status": run.status, "runId": run_id, "reason": error}


async def _audit_circuit_opened(session, *, trigger: AgentTrigger, actor_id: str | None) -> None:
    """FR-7 通知 owner 的期一落点：审计留痕（面板与运行记录同源可见）。"""
    try:
        from app.services.identity_service import append_audit_log

        await append_audit_log(
            session,
            workspace_id=trigger.workspace_id,
            actor_id=actor_id,
            action="trigger.circuit_opened",
            resource_type="agent_trigger",
            resource_id=trigger.id,
            metadata={
                "name": trigger.name,
                "consecutive_failures": trigger.consecutive_failures,
            },
        )
    except Exception:
        logger.exception("Failed to append trigger circuit audit: trigger=%s", trigger.id)


# ---------------------------------------------------------------------------
# 03 持久队列执行底座：认领 / 心跳 / 取消 watcher / 孤儿收割 / 执行循环
# ---------------------------------------------------------------------------


async def claim_queued_runs_once(limit: int = EXECUTOR_CLAIM_BATCH) -> list[AgentTriggerRun]:
    """认领 queued run（queued→running+执行租约，原子 CAS）。

    ``FOR UPDATE SKIP LOCKED``：多实例并发认领互斥——同一 run 只被一个实例
    成功置为 running（其余实例看不到该行）。认领失败（他人先认领）静默跳过。
    """
    now = datetime.now(UTC)
    lease_expiry = now + timedelta(seconds=EXECUTION_LEASE_TTL_SECONDS)
    claimed: list[AgentTriggerRun] = []
    async with session_factory.create_session() as session:
        candidate_ids = (
            select(AgentTriggerRun.id)
            .where(AgentTriggerRun.status == "queued")
            .order_by(AgentTriggerRun.created_at.asc())
            .limit(max(1, limit))
            .with_for_update(skip_locked=True)
        )
        rows = (
            (await session.execute(select(AgentTriggerRun).where(AgentTriggerRun.id.in_(candidate_ids))))
            .scalars()
            .all()
        )
        for run in rows:
            # CAS：仍为 queued 才认领（双保险——SKIP LOCKED 已隔离，防御竞态窗口）
            refreshed = (
                await session.execute(
                    select(AgentTriggerRun).where(
                        AgentTriggerRun.id == run.id, AgentTriggerRun.status == "queued"
                    )
                )
            ).scalar_one_or_none()
            if refreshed is None:
                continue
            refreshed.status = "running"
            refreshed.started_at = now
            refreshed.execution_lease_owner = _INSTANCE_ID
            refreshed.execution_lease_expires_at = lease_expiry
            claimed.append(refreshed)
        await session.commit()
    if claimed:
        logger.info("Executor claimed queued runs: count=%d instance=%s", len(claimed), _INSTANCE_ID)
    return claimed


async def _heartbeat_lease(run_id: str, stop: asyncio.Event) -> None:
    """执行租约心跳：每 30s 续期（TTL 90s）。任务结束即停。"""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=EXECUTION_LEASE_HEARTBEAT_SECONDS)
            break
        except TimeoutError:
            pass
        try:
            async with session_factory.create_session() as session:
                await session.execute(
                    update(AgentTriggerRun)
                    .where(
                        AgentTriggerRun.id == run_id,
                        AgentTriggerRun.execution_lease_owner == _INSTANCE_ID,
                    )
                    .values(
                        execution_lease_expires_at=(
                            datetime.now(UTC) + timedelta(seconds=EXECUTION_LEASE_TTL_SECONDS)
                        )
                    )
                )
                await session.commit()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Lease heartbeat failed: run=%s", run_id)


async def _watch_cancel(run_id: str, task: asyncio.Task, stop: asyncio.Event) -> None:
    """取消 watcher：轮询 DB 终态标记（03 跨实例 lifecycle）——任实例取消，
    本实例的执行协作中止（CancelledError 传播穿 workflow/agent 会话）。"""
    try:
        while not stop.is_set() and not task.done():
            await asyncio.sleep(CANCEL_WATCH_SECONDS)
            async with session_factory.create_session() as session:
                status = await session.scalar(
                    select(AgentTriggerRun.status).where(AgentTriggerRun.id == run_id)
                )
            if status == "cancelled":
                logger.info("Cancel observed, aborting execution: run=%s", run_id)
                task.cancel("user_cancelled")
                return
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Cancel watcher failed: run=%s", run_id)


async def _execute_pinned_plan_target(run: AgentTriggerRun) -> dict[str, Any]:
    """钉住计划目标（工作流新语义 = 被钉住的计划，v3.0）。

    钉住运行 = 以已批准计划的步骤编排驱动一次新的 agent 会话（approval_mode
    沿 17/FR-8 常驻口径 risk_only——钉住不构成免审批）。预算取调度规格的
    max_steps（缺省 5、平台钳 20）。
    """
    from app.schemas.agent_chat import AgentChatRequest
    from app.services.agent_chat_service import execute_agent_chat
    from app.services.agent_event_store import PinnedRunCorrelation
    from app.services.model_service import ModelConfigService

    snapshot = dict(run.input_snapshot or {})
    plan_id = snapshot.get("planId")
    plan_revision = snapshot.get("planRevision")
    if (
        not isinstance(plan_id, str)
        or not plan_id
        or run.trigger_id != f"{PINNED_PLAN_TRIGGER_PREFIX}{plan_id}"
        or type(plan_revision) is not int
        or plan_revision < 1
    ):
        raise ValueError("Pinned run has an invalid plan snapshot")
    steps = snapshot.get("steps") or []
    plan_lines = [
        f"{i}. {step.get('content') if isinstance(step, dict) else step}"
        for i, step in enumerate(steps, start=1)
    ]
    prompt = (
        "请严格按以下已批准的计划执行（被钉住的计划，确定性复跑）：\n"
        + "\n".join(plan_lines)
    )
    budget = snapshot.get("schedule") or {}
    max_steps = min(int(budget.get("max_steps") or 5), AGENT_MAX_STEPS_CEILING)
    async with session_factory.create_session() as session:
        config = await ModelConfigService(session).get_config(run.workspace_id)
        request = AgentChatRequest(
            surface="workspace_agent",
            workspace_id=run.workspace_id,
            prompt=prompt[:5000],
            max_steps=max_steps,
            approval_mode="risk_only",
        )
        response = await execute_agent_chat(
            session,
            request,
            model_config=config,
            trusted_actor_id=run.created_by,
            pinned_run=PinnedRunCorrelation(plan_id, plan_revision, run.id),
        )
        await session.commit()
    response_status = (getattr(response, "status", "") or "").lower()
    approval_requests = list(getattr(response, "approval_requests", []) or [])
    if approval_requests or response_status in ("interrupted", "waiting_approval", "suspended"):
        return {
            "status": "waiting_approval",
            "ref_type": "agent_session",
            "ref_id": getattr(response, "conversation_id", "") or "",
            "error": "等待人工审批",
            "cost": {"tool_calls": len(list(getattr(response, "tool_calls", []) or []))},
        }
    if response_status in ("succeeded", "completed", "success"):
        content = response.content
        message_id = response._terminal_message_id
        delivery_snapshot = None
        if message_id and response.conversation_id and content.strip():
            delivery_snapshot = {
                "content": content,
                "contentHash": f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}",
                "messageId": message_id,
            }
        return {
            "status": "succeeded",
            "ref_type": "agent_session",
            "ref_id": getattr(response, "conversation_id", "") or "",
            "error": "",
            "delivery_snapshot": delivery_snapshot,
            "cost": {"tool_calls": len(list(getattr(response, "tool_calls", []) or []))},
        }
    return {
        "status": response_status or "failed",
        "ref_type": "agent_session",
        "ref_id": getattr(response, "conversation_id", "") or "",
        "error": "; ".join(getattr(response, "errors", []) or [])[:2000],
    }


async def execute_claimed_run(run: AgentTriggerRun) -> None:
    """执行单个已认领 run：取消 watcher + 租约心跳包裹目标执行，finalize 收口。

    钉住计划形态（trigger_type=pinned_plan，trigger_id=`plan:<id>`）无
    AgentTrigger 行——目标切换为钉住计划执行器，finalize 走纯 run 终态。
    """
    trigger_id = run.trigger_id
    run_id = run.id
    workspace_id = run.workspace_id
    started_at = run.started_at or datetime.now(UTC)
    event_payload = dict(run.input_snapshot or {})
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
    if trigger is None and run.trigger_type == "pinned_plan":
        target = _execute_pinned_plan_target(run)
    elif trigger is None:
        await _finalize_run(
            trigger_id,
            run_id=run_id,
            workspace_id=workspace_id,
            execution={"status": "failed", "ref_type": None, "ref_id": None, "error": "trigger_missing"},
            now=started_at,
        )
        return
    else:
        target = _execute_target(trigger, event_payload)

    execution_task = asyncio.create_task(target)
    stop = asyncio.Event()
    watcher = asyncio.create_task(_watch_cancel(run_id, execution_task, stop))
    heartbeat = asyncio.create_task(_heartbeat_lease(run_id, stop))
    try:
        execution = await execution_task
    except asyncio.CancelledError:
        # 用户取消（watcher 触发）或实例关停：终态已由 cancel_run 落 cancelled，
        # 这里不覆盖（finalize CAS 守卫兜底）。等待中的目标执行已被取消。
        logger.info("Trigger run execution cancelled: run=%s", run_id)
        execution = {"status": "cancelled", "ref_type": None, "ref_id": None, "error": "user_cancelled"}
    except Exception as exc:
        # FR-7：异常也是失败——必须进入熔断计数，不允许静默吞掉
        logger.exception("Trigger execution raised: trigger=%s", trigger_id)
        execution = {"status": "failed", "ref_type": None, "ref_id": None, "error": str(exc)[:2000]}
    finally:
        stop.set()
        watcher.cancel()
        heartbeat.cancel()
        for side_task in (watcher, heartbeat):
            try:
                await side_task
            except (asyncio.CancelledError, Exception):
                pass
    if execution.get("status") != "cancelled":
        await _finalize_run(
            trigger_id,
            run_id=run_id,
            workspace_id=workspace_id,
            execution=execution,
            now=started_at,
        )


async def reap_lost_runs_once() -> int:
    """孤儿收割：running 且执行租约过期的 run → interrupted（如实标注可接管）。

    实例失联（进程死/断电）后 asyncio 任务不复存在——诚实语义是「执行中断，
    agent 目标可经会话接管续跑（FR-11 conversationId）」，不是静默卡死。
    """
    now = datetime.now(UTC)
    async with session_factory.create_session() as session:
        rows = (
            (
                await session.execute(
                    select(AgentTriggerRun).where(
                        AgentTriggerRun.status == "running",
                        AgentTriggerRun.execution_lease_expires_at.is_not(None),
                        AgentTriggerRun.execution_lease_expires_at < now,
                    )
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        reaped = 0
        for run in rows:
            run.status = "interrupted"
            run.terminal_reason = (
                "execution_lease_lost: 执行实例（owner="
                f"{run.execution_lease_owner or 'unknown'}）失联，任务中断；"
                "agent 目标可经会话接管续跑，workflow 目标请回放运行"
            )
            run.finished_at = now
            reaped += 1
        if reaped:
            await session.commit()
            logger.warning("Reaped lost trigger runs: count=%d", reaped)
        return reaped


async def run_executor_tick(limit: int = EXECUTOR_CLAIM_BATCH) -> int:
    """单轮执行 tick：收割失联孤儿 → 认领 queued → 逐个执行（有界并发）。"""
    try:
        await reap_lost_runs_once()
    except Exception:
        logger.exception("Run reaper tick failed")
    try:
        claimed = await claim_queued_runs_once(limit)
    except Exception:
        logger.exception("Executor claim tick failed")
        return 0
    if not claimed:
        return 0
    semaphore = asyncio.Semaphore(EXECUTOR_CONCURRENCY)

    async def _bounded(run: AgentTriggerRun) -> None:
        async with semaphore:
            try:
                await execute_claimed_run(run)
            except Exception:
                logger.exception("Executor run failed: run=%s", run.id)

    await asyncio.gather(*(_bounded(run) for run in claimed))
    return len(claimed)


async def agent_trigger_executor_loop() -> None:
    """持久队列执行器循环：等唤醒（fire/cron 投递）或 5s 周期兜底扫描。

    多实例各自跑本循环——queued 行被任一实例认领（SKIP LOCKED 互斥），
    实例重启后其余实例（或重启后的自己）继续认领积压 queued。
    """
    while True:
        try:
            await asyncio.wait_for(_executor_wake.wait(), timeout=5)
        except TimeoutError:
            pass
        _executor_wake.clear()
        try:
            await run_executor_tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Agent trigger executor tick failed")


# ---------------------------------------------------------------------------
# 被钉住的计划（fixed plan）调度（v3.0）：pinned → 定时确定性复跑
# ---------------------------------------------------------------------------

PINNED_PLAN_TRIGGER_PREFIX = "plan:"


async def run_due_pinned_plans_once(now: datetime | None = None) -> int:
    """到期钉住计划扫描：CAS 推进 next_run_at 与投递 queued 同事务（03 口径）。

    pinned_schedule 形态复用 17 模块触发语义：
    ``{"scheduleType": "interval"|"daily", "intervalMinutes": N,
    "timeOfDay": "HH:MM", "weekdays": [1-5], "timezone": "...",
    "nextRunAt": <iso>, "maxSteps": N}``——CAS 更新 ``pinned_schedule`` 内的
    ``nextRunAt``（JSONB 原子改写），双实例不重复投递；重启后 queued 仍在库。
    """
    from datetime import timezone as _tz

    now = (now or datetime.now(UTC)).astimezone(_tz.utc)
    from app.models.agent_plan import PLAN_STATUS_PINNED, AgentPlan
    from app.services.workflow_schedule_service import calculate_next_run

    enqueued = 0
    async with session_factory.create_session() as session:
        rows = (
            (
                await session.execute(
                    select(AgentPlan).where(AgentPlan.status == PLAN_STATUS_PINNED)
                )
            )
            .scalars()
            .all()
        )
        for plan in rows:
            schedule = dict(plan.pinned_schedule or {})
            if not schedule.get("scheduleType"):
                continue  # 无调度规格的钉住计划只保存不复跑（手动回放走计划面）
            next_run_raw = schedule.get("nextRunAt")
            try:
                next_run_at = (
                    datetime.fromisoformat(str(next_run_raw)) if next_run_raw else None
                )
            except ValueError:
                next_run_at = None
            if next_run_at is None:
                # 首次调度：now 起算下一周期（不等首个到期点，立即投递首轮）
                next_run_at = now
            if next_run_at > now:
                continue
            following = calculate_next_run(
                schedule_type=str(schedule.get("scheduleType") or "interval"),
                now=now,
                timezone=str(schedule.get("timezone") or "Asia/Shanghai"),
                interval_minutes=schedule.get("intervalMinutes"),
                time_of_day=schedule.get("timeOfDay"),
                weekdays=schedule.get("weekdays") or [],
            )
            schedule["nextRunAt"] = following.isoformat()
            plan.pinned_schedule = schedule
            run = AgentTriggerRun(
                id=str(uuid.uuid4()),
                trigger_id=f"{PINNED_PLAN_TRIGGER_PREFIX}{plan.id}",
                workspace_id=plan.workspace_id,
                trigger_type="pinned_plan",
                event_type="pinned_plan",
                event_summary=f"钉住计划第 {plan.plan_revision} 版定时复跑",
                input_snapshot={
                    "planId": plan.id,
                    "planRevision": plan.plan_revision,
                    "steps": plan.steps or [],
                    "schedule": schedule,
                },
                dedup_key=None,
                status="queued",
                created_by=plan.created_by,
            )
            session.add(run)
            enqueued += 1
        await session.commit()
    if enqueued:
        _executor_wake.set()
        logger.info("Pinned plans enqueued: count=%d", enqueued)
    return enqueued


async def pinned_plan_scheduler_loop() -> None:
    """钉住计划调度循环（多实例安全：CAS nextRunAt 原子改写防重复投递）。"""
    while True:
        try:
            await run_due_pinned_plans_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Pinned plan scheduler tick failed")
        await asyncio.sleep(60)


async def run_due_agent_triggers_once(now: datetime | None = None) -> int:
    """到期扫描（FR-2a）——v3.0 起 claim 与投递同事务（持久队列无丢失窗口）。

    推进 next_run_at（防双发）与投递 queued run 原子提交：进程在 claim 后
    重启不再丢触发——queued 行已在库，执行器重启后继续认领。FR-6 守卫不满足
    时（并发满/限频）投递跳过且 next_run_at 已推进——下个周期正常补跑。
    """
    now = (now or datetime.now(UTC)).astimezone(UTC)
    enqueued = 0
    async with session_factory.create_session() as claim_session:
        rows = (
            (
                await claim_session.execute(
                    select(AgentTrigger).where(
                        AgentTrigger.enabled.is_(True),
                        AgentTrigger.status == TRIGGER_STATUS_ACTIVE,
                        AgentTrigger.trigger_type == "cron",
                        AgentTrigger.next_run_at <= now,
                    )
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            row.next_run_at = calculate_next_run(
                schedule_type=row.schedule_type,
                now=now,
                timezone=row.timezone,
                interval_minutes=row.interval_minutes,
                time_of_day=row.time_of_day,
                weekdays=row.weekdays,
            )
            # 同事务投递（FR-6 守卫不满足则跳过——enqueue 前置检查；
            # filter_mismatch 的丢弃计数已在 _preflight 内累加，此处不重复）
            skip_reason = await _preflight(
                claim_session, row, now=now, event_payload=None, dedup_key=None
            )
            if skip_reason is None:
                await _enqueue_run(
                    claim_session,
                    row,
                    event_type="cron",
                    event_summary="定时到期",
                    event_payload=None,
                    dedup_key=None,
                    now=now,
                )
                enqueued += 1
        await claim_session.commit()
    if enqueued:
        _executor_wake.set()
    return enqueued


async def agent_trigger_scheduler_loop() -> None:
    """进程内调度循环（与 workflow scheduler_loop 同模式，单实例语义）。"""
    while True:
        try:
            await run_due_agent_triggers_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Agent trigger tick failed")
        await asyncio.sleep(30)


def serialize_run(run: AgentTriggerRun) -> dict[str, Any]:
    """FR-9：运行记录序列化——可回答谁触发/为什么/花多少/做了什么。

    agent 目标的 run_ref_id 即会话 ID（FR-11 接管=打开该会话继续对话）。
    """

    def iso(value: datetime | None) -> str | None:
        return value.isoformat() if value else None

    return {
        "id": run.id,
        "triggerId": run.trigger_id,
        "workspaceId": run.workspace_id,
        "triggerType": run.trigger_type,
        "eventType": run.event_type,
        "eventSummary": run.event_summary or "",
        "inputSnapshot": run.input_snapshot or {},
        "runRefType": run.run_ref_type,
        "runRefId": run.run_ref_id,
        "conversationId": run.run_ref_id if run.run_ref_type == "agent_session" else None,
        "status": run.status,
        "terminalReason": run.terminal_reason or "",
        "cost": run.cost or {},
        "startedAt": iso(run.started_at),
        "finishedAt": iso(run.finished_at),
        "createdAt": iso(run.created_at),
    }


async def list_runs(
    trigger_id: str, *, offset: int = 0, limit: int = 30
) -> tuple[list[AgentTriggerRun], int]:
    """FR-9：运行历史（新→旧，分页）。"""
    async with session_factory.create_session() as session:
        total = (
            await session.execute(
                select(func.count())
                .select_from(AgentTriggerRun)
                .where(AgentTriggerRun.trigger_id == trigger_id)
            )
        ).scalar_one()
        rows = (
            (
                await session.execute(
                    select(AgentTriggerRun)
                    .where(AgentTriggerRun.trigger_id == trigger_id)
                    .order_by(AgentTriggerRun.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total


async def cancel_run(workspace_id: str, run_id: str) -> AgentTriggerRun | None:
    """FR-11：取消运行——queued/running 标记取消；已终态原样返回。

    v3.0 03 跨实例 lifecycle：取消落 DB 终态标记——
    * ``queued``：直接终态，执行器认领时跳过（认领 CAS 只认 queued）；
    * ``running``：执行侧 watcher（3s 轮询）读到 cancelled 即协作中止
      （CancelledError 传播穿 workflow/agent 会话）——取消请求与执行可能
      在不同实例，DB 标记是共享面，**任实例取消、其余实例同步停机**；
    * workflow 目标若在本进程（_ACTIVE_RUN_TASKS），追加进程内直接取消，
      停机延迟从 3s 轮询降到即时。
    """
    async with session_factory.create_session() as session:
        run = await session.get(AgentTriggerRun, run_id, with_for_update=True)
        if run is None or run.workspace_id != workspace_id:
            return None
        if run.status in ("queued", "running"):
            run.status = "cancelled"
            run.terminal_reason = "user_cancelled"
            run.finished_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(run)
    if run.run_ref_type == "workflow_run" and run.run_ref_id:
        try:
            from app.services.workflow_service import cancel_active_workflow_run

            cancel_active_workflow_run(run.run_ref_id, workspace_id)
        except Exception:
            logger.exception("In-process workflow cancel bridge failed: run=%s", run_id)
    return run


async def trigger_month_stats(trigger_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """FR-10：按月聚合（运行数/状态分布/预算消耗与告警旗标）。"""
    now = now or datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
        if trigger is None:
            return {}
        rows = (
            await session.execute(
                select(AgentTriggerRun.status, func.count())
                .where(
                    AgentTriggerRun.trigger_id == trigger_id,
                    AgentTriggerRun.created_at >= month_start,
                )
                .group_by(AgentTriggerRun.status)
            )
        ).all()
    by_status = {status: int(count) for status, count in rows}
    monthly = int((trigger.budget or {}).get("monthly_budget_runs") or 0)
    consumed = sum(
        count
        for status, count in by_status.items()
        if status in ("succeeded", "failed", "budget_exhausted", "cancelled", "interrupted")
    )
    return {
        "month": month_start.strftime("%Y-%m"),
        "runs": sum(by_status.values()),
        "byStatus": by_status,
        "budget": {
            "monthlyBudgetRuns": monthly,
            "used": consumed,
            "usedRatio": round(consumed / monthly, 4) if monthly else None,
            "alerts": {
                "at80": bool(monthly and consumed >= int(monthly * 0.8)),
                "at100": bool(monthly and consumed >= monthly),
            },
        },
    }
