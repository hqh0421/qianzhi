"""常驻任务与事件触发 API（模块 17 FR-1：统一 Trigger 契约层）。

能力位：automation.read（读）/ automation.write（建改启停轮换）/ automation.delete（删）。
webhook_secret 只在创建与轮换响应中出现一次，其余任何响应不回传。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.services.agent_trigger_service import AgentTriggerService, serialize_trigger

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
