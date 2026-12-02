"""常驻任务触发执行（模块 17）：三类触发源共用的统一执行入口。

顺序遵循 PRD §6：守卫（启用/状态/频率，FR-6）→ 运行记录（FR-9）→
执行（workflow 走 run_workflow、agent 走 execute_agent_chat——触发只是新入口，
执行复用统一 Core 的权限/审批/Trace）→ 结果与熔断回写（FR-7）。

预算语义（FR-4）：cron 到期与事件入站在本入口汇聚；agent 路径将预算中的
max_steps 注入 AgentChatRequest（平台硬上限 20 步）；token/时长/工具调用
维度的确定性终止随有界执行包装器落地。幂等（FR-5）：cron 由到期 claim 防重，
webhook 重复投递的去重随 FR-2b 在本入口前挂接。
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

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
    """统一触发执行入口（PRD §6 主链）。返回 {status, runId, reason}。"""
    now = now or datetime.now(UTC)
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
        if trigger is None or not trigger.enabled or trigger.status != TRIGGER_STATUS_ACTIVE:
            return {"status": "skipped", "reason": "trigger_inactive"}
        if (
            trigger.min_interval_seconds
            and trigger.last_run_at
            and now - trigger.last_run_at < timedelta(seconds=trigger.min_interval_seconds)
        ):
            # FR-6：单 Trigger 最小间隔
            return {"status": "skipped", "reason": "rate_limited"}
        # FR-3：先过滤后唤醒——不满足条件直接丢弃计数，不产生任何模型调用（验收场景 6）
        if trigger.event_filter:
            mismatch = _filter_mismatch(trigger.event_filter, event_payload or {})
            if mismatch:
                trigger.filtered_count = (trigger.filtered_count or 0) + 1
                await session.commit()
                logger.info(
                    "Trigger event filtered: trigger=%s field=%s filtered_count=%d",
                    trigger_id,
                    mismatch,
                    trigger.filtered_count,
                )
                return {"status": "filtered", "reason": f"filter_mismatch:{mismatch}"}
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
            return {"status": "skipped", "reason": "concurrency_limited"}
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
            return {"status": "skipped", "reason": "workspace_quota_limited"}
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
                return {
                    "status": "duplicate",
                    "runId": existing.id,
                    "reason": "idempotent_replay",
                    "result": existing.status,
                }
        run = AgentTriggerRun(
            id=str(uuid.uuid4()),
            trigger_id=trigger.id,
            workspace_id=trigger.workspace_id,
            trigger_type=trigger.trigger_type,
            event_type=event_type,
            event_summary=(event_summary or "")[:2000],
            input_snapshot=event_payload or trigger.input_mapping or {},
            dedup_key=dedup_key,
            status="running",
            started_at=now,
            created_by=trigger.created_by,
        )
        session.add(run)
        await session.commit()
        run_id = run.id
        workspace_id = trigger.workspace_id

    try:
        execution = await _execute_target(trigger, event_payload)
    except Exception as exc:
        # FR-7：异常也是失败——必须进入熔断计数，不允许静默吞掉
        logger.exception("Trigger execution raised: trigger=%s", trigger_id)
        execution = {"status": "failed", "ref_type": None, "ref_id": None, "error": str(exc)[:2000]}
    return await _finalize_run(
        trigger_id,
        run_id=run_id,
        workspace_id=workspace_id,
        execution=execution,
        now=now,
    )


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
    """运行结果回写 + FR-7 熔断计数 + FR-10 预算阈值 + trigger 最近状态。"""
    status = execution.get("status") or "failed"
    ok = status in ("succeeded", "completed", "success")
    budget_exhausted = status == "budget_exhausted"
    waiting_approval = status == "waiting_approval"
    error = (execution.get("error") or "")[:2000]
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
        run = await session.get(AgentTriggerRun, run_id)
        if trigger is None or run is None:
            return {"status": "failed", "runId": run_id, "reason": "record_missing"}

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
        if monthly and run.status in ("succeeded", "failed", "budget_exhausted", "cancelled"):
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            month_runs = (
                await session.execute(
                    select(func.count())
                    .select_from(AgentTriggerRun)
                    .where(
                        AgentTriggerRun.trigger_id == trigger.id,
                        AgentTriggerRun.created_at >= month_start,
                        AgentTriggerRun.status.in_(
                            ("succeeded", "failed", "budget_exhausted", "cancelled")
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


async def run_due_agent_triggers_once(now: datetime | None = None) -> int:
    """到期扫描（FR-2a）：claim（推进 next_run_at）后逐个 fire——同一 tick 防双发。"""
    now = (now or datetime.now(UTC)).astimezone(UTC)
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
        trigger_ids = [row.id for row in rows]
        await claim_session.commit()

    for trigger_id in trigger_ids:
        try:
            await fire_trigger(trigger_id, source="cron", event_type="cron", event_summary="定时到期")
        except Exception:
            logger.exception("Agent trigger fire failed: trigger=%s", trigger_id)
    return len(trigger_ids)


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
    """FR-11：取消运行——running 标记取消；已终态原样返回。

    in-flight 进程级取消：workflow 随 03 durable 取消语义（v3.0）、
    agent 会话可经既有会话取消通道接管；本操作保证台账终态一致。
    """
    async with session_factory.create_session() as session:
        run = await session.get(AgentTriggerRun, run_id)
        if run is None or run.workspace_id != workspace_id:
            return None
        if run.status == "running":
            run.status = "cancelled"
            run.terminal_reason = "user_cancelled"
            run.finished_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(run)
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
        if status in ("succeeded", "failed", "budget_exhausted", "cancelled")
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
