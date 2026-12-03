"""模型网关集成 API（模块 06 §10 · 06/FR-2，v2.9.4）。

网关 = ZhiShu（LiteLLM Proxy）；千智为适配层——签发/吊销/用量/策略四端点，
网关侧为唯一事实源。集成未启用（origin/master_key 缺省）时 409 显式拒绝。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.services.model_gateway_service import (
    get_gateway_key_usage,
    is_enabled,
    issue_gateway_key,
    revoke_gateway_key,
    update_gateway_key_models,
)

router = APIRouter(dependencies=[Depends(current_workspace_context)])


class KeyIssueBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    allowed_models: list[str] | None = None
    monthly_budget_usd: float | None = None
    duration_days: int | None = None


class KeyRevokeBody(BaseModel):
    key: str = Field(min_length=1)


class KeyUsageBody(BaseModel):
    key: str = Field(min_length=1)


class KeyModelsBody(BaseModel):
    key: str = Field(min_length=1)
    allowed_models: list[str]


def _require_enabled() -> None:
    if not is_enabled():
        raise HTTPException(
            status_code=409,
            detail={"code": "model_gateway_not_configured", "message": "模型网关集成未配置（origin/master_key）"},
        )


@router.post(
    "/keys",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def issue_key(body: KeyIssueBody, context: WorkspaceContext = Depends(current_workspace_context)):
    """签发网关虚拟密钥（①凭据生命周期）——sk- 密钥仅本次响应返回。"""
    _require_enabled()
    return await issue_gateway_key(
        current_workspace_id(),
        user_id=context.user.id if context.user else None,
        name=body.name,
        allowed_models=body.allowed_models,
        monthly_budget_usd=body.monthly_budget_usd,
        duration_days=body.duration_days,
        actor_id=context.user.id if context.user else None,
    )


@router.post(
    "/keys/revoke",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def revoke_key(body: KeyRevokeBody, context: WorkspaceContext = Depends(current_workspace_context)):
    """吊销网关虚拟密钥（撤销后网关侧立即拒绝该密钥流量）。"""
    _require_enabled()
    return await revoke_gateway_key(
        current_workspace_id(),
        key=body.key,
        actor_id=context.user.id if context.user else None,
    )


@router.post(
    "/keys/models",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def update_key_models(body: KeyModelsBody, context: WorkspaceContext = Depends(current_workspace_context)):
    """③策略下发——更新密钥可用模型白名单（网关侧执行）。"""
    _require_enabled()
    return await update_gateway_key_models(
        current_workspace_id(),
        key=body.key,
        allowed_models=body.allowed_models,
        actor_id=context.user.id if context.user else None,
    )


@router.post(
    "/keys/usage",
    dependencies=[Depends(require_workspace_capability("automation.read"))],
)
async def get_key_usage(body: KeyUsageBody):
    """②用量回流（拉模式）——按密钥 spend/usage（POST 避免密钥入 URL/日志）。"""
    _require_enabled()
    return await get_gateway_key_usage(body.key)
