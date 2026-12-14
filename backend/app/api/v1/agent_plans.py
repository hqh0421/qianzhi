"""计划最小面 API（AgentOS 阶段一，v3.0）：只读 + 批准 + 钉住。

PRODUCT_DIRECTION 裁决（2026-12-04）：计划最小面 = 只读 + 批准，随 v3.0
作为 v2 收口可见面。能力位沿用 automation 域：读 = automation.read，
批准/钉住 = automation.write（写动作挂审批的既有语义不变）。
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.services import agent_plan_service, identity_service
from app.services.agent_plan_service import DeliveryReviewConflictError, PlanStatusError

router = APIRouter(tags=["agent-plans"])  # 前缀在 main.py 挂载处给（避免双前缀——v3.0.1 冒烟实测修正）


class PinPlanRequest(BaseModel):
    schedule: dict[str, Any] = Field(default_factory=dict, description="钉住调度规格（cron/event 引用形态）")


class ReviewPlanDeliveryRequest(BaseModel):
    decision: Literal["accepted", "returned"]
    content_hash: str = Field(alias="contentHash", pattern=r"^sha256:[0-9a-f]{64}$")
    reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def normalize_reason(self):
        self.reason = (self.reason or "").strip() or None
        if self.decision == "returned" and self.reason is None:
            raise ValueError("退回成果必须填写原因")
        return self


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


@router.get("/{plan_id}/audit")
async def plan_audit(
    plan_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("automation.read")),
    limit: int = Query(default=200, ge=1, le=500),
    after: int = Query(default=0, ge=0),
):
    """Read pinned execution events across runs of this plan version."""
    view = await agent_plan_service.plan_audit_view(
        context.workspace_id, plan_id, after_id=after, limit=limit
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


@router.get("/{plan_id}/runs")
async def list_plan_runs(
    plan_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    context: WorkspaceContext = Depends(require_workspace_capability("automation.read")),
):
    """钉住计划运行列表（PLAN-4 AC4）：运行记录带 plan_version + content_hash。"""
    result = await agent_plan_service.list_plan_runs(
        context.workspace_id,
        plan_id,
        offset=offset,
        limit=limit,
        actor_user_id=_actor_id(context),
        can_read_delivery=identity_service.has_capability(context.role, "workflow.run"),
        can_review_delivery=identity_service.has_capability(context.role, "automation.write"),
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    items, total = result
    return {"runs": items, "total": total, "offset": offset, "limit": limit}


@router.post(
    "/{plan_id}/runs/{run_id}/review",
    dependencies=[
        Depends(require_workspace_capability("workflow.run")),
        Depends(require_csrf_token),
    ],
)
async def review_plan_delivery(
    plan_id: str,
    run_id: str,
    request: ReviewPlanDeliveryRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("automation.write")),
):
    try:
        delivery = await agent_plan_service.review_plan_delivery(
            context.workspace_id,
            plan_id,
            run_id,
            actor_user_id=_actor_id(context),
            decision=request.decision,
            content_hash=request.content_hash,
            reason=request.reason,
        )
    except DeliveryReviewConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if delivery is None:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return {"delivery": delivery}


@router.get(
    "/{plan_id}/versions",
    dependencies=[Depends(require_workspace_capability("automation.read"))],
)
async def list_plan_versions(
    plan_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
):
    """计划版本线（PLAN-5 AC1）：版本化全保留的 draft 历史 + 当前形态，revision 升序。"""
    result = await agent_plan_service.list_plan_versions(
        current_workspace_id(), plan_id, offset=offset, limit=limit
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    rows, total = result
    return {
        "versions": [agent_plan_service.serialize_plan_version(row) for row in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get(
    "/{plan_id}/versions/{revision}",
    dependencies=[Depends(require_workspace_capability("automation.read"))],
)
async def get_plan_version(plan_id: str, revision: int):
    """单一版本详情（PLAN-5 AC1：跨工作区 / 非谱系版本统一 404）。"""
    row = await agent_plan_service.get_plan_version(current_workspace_id(), plan_id, revision)
    if row is None:
        raise HTTPException(status_code=404, detail="Plan version not found")
    return agent_plan_service.serialize_plan_version(row)


# _plan_or_404 预留：后续接线运行面时复用（当前最小面各端点直接走服务层校验）
__all__ = ["router", "_plan_or_404"]
