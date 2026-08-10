from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.services.workflow_schedule_service import WorkflowScheduleService, serialize_schedule

router = APIRouter(dependencies=[Depends(current_workspace_context)])


class ScheduleBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(min_length=1, max_length=120)
    enabled: bool = True
    schedule_type: str = Field(alias="scheduleType")
    interval_minutes: int | None = Field(default=None, alias="intervalMinutes")
    time_of_day: str | None = Field(default=None, alias="timeOfDay")
    weekdays: list[int] = Field(default_factory=list)
    timezone: str = "Asia/Shanghai"
    inputs: dict = Field(default_factory=dict)


class SchedulePatch(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    schedule_type: str | None = Field(default=None, alias="scheduleType")
    interval_minutes: int | None = Field(default=None, alias="intervalMinutes")
    time_of_day: str | None = Field(default=None, alias="timeOfDay")
    weekdays: list[int] | None = None
    timezone: str | None = None
    inputs: dict | None = None


@router.get("/{workflow_id}/schedules")
async def list_schedules(workflow_id: str, _: WorkspaceContext = Depends(require_workspace_capability("workflow.run"))):
    async with session_factory.create_session() as session:
        rows = await WorkflowScheduleService(session).list(current_workspace_id(), workflow_id)
        return {"schedules": [serialize_schedule(row) for row in rows]}


@router.post("/{workflow_id}/schedules")
async def create_schedule(
    workflow_id: str,
    body: ScheduleBody,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    async with session_factory.create_session() as session:
        try:
            row = await WorkflowScheduleService(session).create(
                workspace_id=current_workspace_id(),
                workflow_id=workflow_id,
                actor_id=context.user.id if context.user else None,
                data=body.model_dump(),
            )
            await session.commit()
            return serialize_schedule(row)
        except ValueError as exc:
            await session.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{workflow_id}/schedules/{schedule_id}")
async def update_schedule(
    workflow_id: str,
    schedule_id: str,
    body: SchedulePatch,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    async with session_factory.create_session() as session:
        try:
            row = await WorkflowScheduleService(session).update(
                current_workspace_id(), workflow_id, schedule_id, body.model_dump(exclude_unset=True)
            )
            if row is None:
                raise HTTPException(status_code=404, detail="定时计划不存在")
            await session.commit()
            return serialize_schedule(row)
        except ValueError as exc:
            await session.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{workflow_id}/schedules/{schedule_id}")
async def delete_schedule(
    workflow_id: str,
    schedule_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    async with session_factory.create_session() as session:
        try:
            deleted = await WorkflowScheduleService(session).delete(current_workspace_id(), workflow_id, schedule_id)
            if not deleted:
                raise HTTPException(status_code=404, detail="定时计划不存在")
            await session.commit()
            return {"deleted": True}
        except ValueError as exc:
            await session.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
