"""计划最小面 API（AgentOS 阶段一，v3.0）：只读 + 批准 + 钉住。

PRODUCT_DIRECTION 裁决（2026-12-04）：计划最小面 = 只读 + 批准，随 v3.0
作为 v2 收口可见面。能力位沿用 automation 域：读 = automation.read，
批准/钉住 = automation.write（写动作挂审批的既有语义不变）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.services import agent_plan_service
from app.services.agent_plan_service import PlanStatusError

router = APIRouter(prefix="/api/v1/agent-plans", tags=["agent-plans"])


class PinPlanRequest(BaseModel):
    schedule: dict[str, Any] = Field(default_factory=dict, description="钉住调度规格（cron/event 引用形态）")


def _actor_id(context: WorkspaceContext) -> str | None:
    return context.user.id if context.user else None


def _plan_or_404(workspace_id: str, plan_id: str):
    async def _resolve():
        async with session_factory.create_session() as session:
            from app.models.agent_plan import AgentPlan

            plan = await session.get(AgentPlan, plan_id)
            if plan is None or plan.workspace_id != workspace_id:
                raise HTTPException(status_code=404, detail="Plan not found")
            session.expunge(plan)
            return plan

    return _resolve()


@router.get("", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def list_plans(
    conversation_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
):
    plans, total = await agent_plan_service.list_plans(
        current_workspace_id(),
        conversation_id=conversation_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return {
        "plans": [agent_plan_service.serialize_plan(plan) for plan in plans],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/{plan_id}", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def get_plan(plan_id: str):
    plan = await agent_plan_service.get_plan(current_workspace_id(), plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return agent_plan_service.serialize_plan(plan)


@router.get(
    "/{plan_id}/audit",
    dependencies=[Depends(require_workspace_capability("automation.read"))],
)
async def plan_audit(plan_id: str, limit: int = Query(default=200, ge=1, le=500)):
    """审计视图投影：计划版本 × 事件流（只读，18/FR-10 v2.0 数据源结论）。"""
    view = await agent_plan_service.plan_audit_view(
        current_workspace_id(), plan_id, limit=limit
    )
    if view is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return view


@router.post(
    "/{plan_id}/approve",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def approve_plan(plan_id: str, context: WorkspaceContext = Depends(current_workspace_context)):
    """批准计划（计划最小面写动作）：draft → approved。"""
    try:
        plan = await agent_plan_service.approve_plan(
            current_workspace_id(), plan_id, actor_user_id=_actor_id(context)
        )
    except PlanStatusError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return agent_plan_service.serialize_plan(plan)


@router.post(
    "/{plan_id}/pin",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def pin_plan(
    plan_id: str,
    request: PinPlanRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """钉住计划（工作流新语义 = 被钉住的计划）：approved → pinned + 调度规格。"""
    try:
        plan = await agent_plan_service.pin_plan(
            current_workspace_id(),
            plan_id,
            actor_user_id=_actor_id(context),
            schedule=request.schedule,
        )
    except PlanStatusError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return agent_plan_service.serialize_plan(plan)


@router.post(
    "/{plan_id}/retire",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def retire_plan(plan_id: str, context: WorkspaceContext = Depends(current_workspace_context)):
    try:
        plan = await agent_plan_service.retire_plan(
            current_workspace_id(), plan_id, actor_user_id=_actor_id(context)
        )
    except PlanStatusError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return agent_plan_service.serialize_plan(plan)


# _plan_or_404 预留：后续接线运行面时复用（当前最小面各端点直接走服务层校验）
__all__ = ["router", "_plan_or_404"]
