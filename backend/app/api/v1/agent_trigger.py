"""常驻任务与事件触发 API（模块 17 FR-1 契约层 + FR-2b 入站 Webhook）。

能力位：automation.read（读）/ automation.write（建改启停轮换）/ automation.delete（删）。
webhook_secret 只在创建与轮换响应中出现一次，其余任何响应不回传。
"""

import hashlib

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.models.agent_trigger import AgentTrigger
from app.services.agent_trigger_execution_service import (
    cancel_run as trigger_cancel_run
)
from app.services.agent_trigger_execution_service import (
    fire_trigger,
    list_runs,
    serialize_run,
    trigger_month_stats,
)
from app.services.agent_trigger_service import (
    AgentTriggerService,
    serialize_trigger,
    verify_webhook_signature,
)

router = APIRouter(dependencies=[Depends(current_workspace_context)])


class TriggerBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(min_length=1, max_length=120)
    trigger_type: str = Field(alias="triggerType")
    target_type: str = Field(alias="targetType")
    target_id: str = Field(alias="targetId")
    budget: dict
    schedule_type: str | None = Field(default=None, alias="scheduleType")
    interval_minutes: int | None = Field(default=None, alias="intervalMinutes")
    time_of_day: str | None = Field(default=None, alias="timeOfDay")
    weekdays: list[int] = Field(default_factory=list)
    timezone: str = "Asia/Shanghai"
    event_type: str | None = Field(default=None, alias="eventType")
    event_filter: dict = Field(default_factory=dict, alias="eventFilter")
    input_mapping: dict = Field(default_factory=dict, alias="inputMapping")
    min_interval_seconds: int = Field(default=0, alias="minIntervalSeconds")
    max_concurrency: int = Field(default=1, alias="maxConcurrency")
    idempotency_window_seconds: int = Field(default=3600, alias="idempotencyWindowSeconds")


class TriggerUpdateBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = Field(default=None, min_length=1, max_length=120)
    target_type: str | None = Field(default=None, alias="targetType")
    target_id: str | None = Field(default=None, alias="targetId")
    budget: dict | None = None
    schedule_type: str | None = Field(default=None, alias="scheduleType")
    interval_minutes: int | None = Field(default=None, alias="intervalMinutes")
    time_of_day: str | None = Field(default=None, alias="timeOfDay")
    weekdays: list[int] | None = None
    timezone: str | None = None
    event_type: str | None = Field(default=None, alias="eventType")
    event_filter: dict | None = Field(default=None, alias="eventFilter")
    input_mapping: dict | None = Field(default=None, alias="inputMapping")
    min_interval_seconds: int | None = Field(default=None, alias="minIntervalSeconds")
    max_concurrency: int | None = Field(default=None, alias="maxConcurrency")
    idempotency_window_seconds: int | None = Field(default=None, alias="idempotencyWindowSeconds")


def _service():
    return AgentTriggerService(session_factory.create_session())


def _bad_request(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.post(
    "",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def create_trigger(body: TriggerBody, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        try:
            trigger, webhook_secret = await AgentTriggerService(session).create(
                context.workspace_id,
                actor_id=context.user.id if context.user else None,
                **body.model_dump(),
            )
        except ValueError as exc:
            raise _bad_request(exc) from exc
        data = serialize_trigger(trigger)
        if webhook_secret:
            data["webhookSecret"] = webhook_secret  # 仅此一次
        return data


@router.get("", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def list_triggers(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    async with session_factory.create_session() as session:
        rows, total = await AgentTriggerService(session).list(
            current_workspace_id(), offset=offset, limit=limit
        )
        return {"items": [serialize_trigger(r) for r in rows], "total": total, "offset": offset, "limit": limit}


@router.get("/{trigger_id}", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def get_trigger(trigger_id: str):
    async with session_factory.create_session() as session:
        trigger = await AgentTriggerService(session).get(current_workspace_id(), trigger_id)
        if trigger is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
        return serialize_trigger(trigger)


@router.patch(
    "/{trigger_id}",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def update_trigger(trigger_id: str, body: TriggerUpdateBody):
    async with session_factory.create_session() as session:
        try:
            trigger = await AgentTriggerService(session).update(
                current_workspace_id(), trigger_id, **body.model_dump(exclude_unset=True)
            )
        except ValueError as exc:
            raise _bad_request(exc) from exc
        if trigger is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
        return serialize_trigger(trigger)


@router.delete(
    "/{trigger_id}",
    dependencies=[Depends(require_workspace_capability("automation.delete")), Depends(require_csrf_token)],
)
async def delete_trigger(trigger_id: str):
    async with session_factory.create_session() as session:
        if not await AgentTriggerService(session).delete(current_workspace_id(), trigger_id):
            raise HTTPException(status_code=404, detail="Trigger not found")
        return {"ok": True}


@router.post(
    "/{trigger_id}/enable",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def enable_trigger(trigger_id: str):
    async with session_factory.create_session() as session:
        trigger = await AgentTriggerService(session).set_enabled(
            current_workspace_id(), trigger_id, enabled=True
        )
        if trigger is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
        return serialize_trigger(trigger)


@router.post(
    "/{trigger_id}/disable",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def disable_trigger(trigger_id: str):
    async with session_factory.create_session() as session:
        trigger = await AgentTriggerService(session).set_enabled(
            current_workspace_id(), trigger_id, enabled=False, reason="user_paused"
        )
        if trigger is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
        return serialize_trigger(trigger)


@router.post(
    "/{trigger_id}/rotate-secret",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def rotate_webhook_secret(trigger_id: str):
    async with session_factory.create_session() as session:
        result = await AgentTriggerService(session).rotate_webhook_secret(
            current_workspace_id(), trigger_id
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
        trigger, secret = result
        data = serialize_trigger(trigger)
        data["webhookSecret"] = secret  # 仅此一次
        return data


@router.get("/{trigger_id}/runs", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def list_trigger_runs(
    trigger_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=200),
):
    """FR-9：运行历史（谁触发/为什么/花多少/做了什么）。"""
    async with session_factory.create_session() as session:
        if await AgentTriggerService(session).get(current_workspace_id(), trigger_id) is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
    rows, total = await list_runs(trigger_id, offset=offset, limit=limit)
    return {"items": [serialize_run(r) for r in rows], "total": total, "offset": offset, "limit": limit}


@router.get("/{trigger_id}/stats", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def get_trigger_stats(trigger_id: str):
    """FR-10：按月聚合与预算消耗（80%/100% 告警旗标）。"""
    async with session_factory.create_session() as session:
        if await AgentTriggerService(session).get(current_workspace_id(), trigger_id) is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
    stats = await trigger_month_stats(trigger_id)
    if not stats:
        raise HTTPException(status_code=404, detail="Trigger not found")
    return stats


@router.post(
    "/{trigger_id}/runs/{run_id}/cancel",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def cancel_trigger_run(trigger_id: str, run_id: str):
    """FR-11：取消运行（running → cancelled；已终态原样返回）。"""
    async with session_factory.create_session() as session:
        run = await session.get(AgentTriggerRun, run_id)
        if run is None or run.trigger_id != trigger_id or run.workspace_id != current_workspace_id():
            raise HTTPException(status_code=404, detail="Run not found")
    result = await trigger_cancel_run(current_workspace_id(), run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return serialize_run(result)


# ── 入站 Webhook（FR-2b）：外部调用者，不挂工作区上下文/CSRF/能力位——鉴权即签名 ──

webhook_router = APIRouter()


@webhook_router.post("/webhook/{trigger_id}")
async def receive_webhook(trigger_id: str, request: Request):
    """入站 Webhook（FR-2b，PRD §6）。

    鉴权：HMAC-SHA256(secret, "{timestamp}.{body}")，头 ``X-Qianzhi-Timestamp`` /
    ``X-Qianzhi-Signature``；校验不通过即拒、不落业务数据。重复投递按幂等键
    返回既有运行结果（FR-5，验收场景 2）。
    """
    import json as _json

    body = await request.body()
    timestamp = request.headers.get("x-qianzhi-timestamp", "")
    signature = request.headers.get("x-qianzhi-signature", "")
    async with session_factory.create_session() as session:
        trigger = await session.get(AgentTrigger, trigger_id)
        if trigger is None or trigger.trigger_type != "webhook":
            raise HTTPException(status_code=404, detail="Trigger not found")
        if not verify_webhook_signature(
            secret=trigger.webhook_secret or "",
            body=body,
            timestamp=timestamp,
            signature=signature,
        ):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        payload = _json.loads(body.decode("utf-8")) if body else {}
        if not isinstance(payload, dict):
            payload = {"raw": str(payload)[:2000]}
    except Exception:
        payload = {"raw": body.decode("utf-8", errors="replace")[:2000]}

    dedup_key = hashlib.sha256(f"{trigger_id}:{body}".encode("utf-8")).hexdigest()[:64]
    result = await fire_trigger(
        trigger_id,
        source="webhook",
        event_type="webhook",
        event_summary=payload.get("title") or payload.get("event") or "webhook",
        event_payload=payload,
        dedup_key=dedup_key,
    )
    return {
        "status": result.get("status"),
        "runId": result.get("runId"),
        "result": result.get("result") or result.get("reason"),
    }


@router.post(
    "/{trigger_id}/fire",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def fire_trigger_now(trigger_id: str):
    """FR-15：立即运行（面板一键运行；manual 源不走去重，允许重复试跑）。"""
    async with session_factory.create_session() as session:
        if await AgentTriggerService(session).get(current_workspace_id(), trigger_id) is None:
            raise HTTPException(status_code=404, detail="Trigger not found")
    result = await fire_trigger(
        trigger_id, source="manual", event_type="manual", event_summary="手动立即运行"
    )
    return {
        "status": result.get("status"),
        "runId": result.get("runId"),
        "result": result.get("result") or result.get("reason"),
    }


@router.post(
    "/{trigger_id}/runs/{run_id}/replay",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def replay_trigger_run(trigger_id: str, run_id: str):
    """FR-15：一键回放——以历史运行的输入快照再跑一次（不走去重）。"""
    async with session_factory.create_session() as session:
        run = await session.get(AgentTriggerRun, run_id)
        if run is None or run.trigger_id != trigger_id or run.workspace_id != current_workspace_id():
            raise HTTPException(status_code=404, detail="Run not found")
        snapshot = dict(run.input_snapshot or {})
        event_type = run.event_type or "replay"
    result = await fire_trigger(
        trigger_id,
        source="replay",
        event_type=event_type,
        event_summary=f"回放运行 {run_id}",
        event_payload=snapshot,
        dedup_key=None,
    )
    return {
        "status": result.get("status"),
        "runId": result.get("runId"),
        "result": result.get("result") or result.get("reason"),
    }
