"""模型网关集成（模块 06 §10 · 06/FR-2，v2.9.4）——ZhiShu（LiteLLM Proxy）适配层。

网关 = ZhiShu（LiteLLM v1.100 fork，`D:/AI/ZhiShu`，litellm_internal_staging）。
LiteLLM Proxy 原生提供 06/FR-2 三接口，本适配层一一对应：
- ①凭据生命周期 → POST /key/generate、POST /key/delete（虚拟密钥）
- ②用量回流（拉模式）→ GET /key/info（按密钥 spend/usage）
- ③策略下发 → POST /key/update（模型白名单 / 预算）

千智不复制网关侧策略状态——网关为模型流量面唯一事实源（06/FR-2 边界：
千智不自建代理面）。全程审计；网关不可达时错误如实上抛（调用方决定降级口径）。
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("service.model_gateway")


def is_enabled() -> bool:
    return bool(settings.model_gateway_origin and settings.model_gateway_master_key)


def _default_models() -> list[str]:
    raw = settings.model_gateway_default_models or ""
    return [m.strip() for m in raw.split(",") if m.strip()]


async def _admin_call(
    method: str, path: str, payload: dict | None = None, params: dict | None = None
) -> Any:
    """LiteLLM Proxy Admin 调用（Bearer master key）。错误如实上抛。"""
    origin = settings.model_gateway_origin.rstrip("/")
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.request(
            method,
            f"{origin}{path}",
            json=payload,
            params=params,
            headers={"Authorization": f"Bearer {settings.model_gateway_master_key}"},
        )
        response.raise_for_status()
        if not response.content:
            return {}
        return response.json()


async def issue_gateway_key(
    workspace_id: str,
    *,
    user_id: str,
    name: str,
    allowed_models: list[str] | None = None,
    monthly_budget_usd: float | None = None,
    duration_days: int | None = None,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """①凭据生命周期——签发虚拟密钥（模型白名单 + 预算 + 归属元数据）。"""
    models = allowed_models if allowed_models is not None else _default_models()
    payload: dict[str, Any] = {
        "key_alias": name[:120] or f"{workspace_id}:{user_id}",
        "models": models,
        "metadata": {"workspace_id": workspace_id, "user_id": user_id, "issued_by": "qianzhi"},
    }
    if monthly_budget_usd and monthly_budget_usd > 0:
        payload["max_budget"] = monthly_budget_usd
        payload["budget_duration"] = "30d"
    if duration_days and duration_days > 0:
        payload["duration"] = f"{duration_days}d"
    result = await _admin_call("POST", "/key/generate", payload)
    try:
        from app.db.session_factory import session_factory
        from app.services.identity_service import append_audit_log

        async with session_factory.create_session() as session:
            await append_audit_log(
                session,
                workspace_id=workspace_id,
                actor_id=actor_id,
                action="model_gateway.key_issued",
                resource_type="model_gateway_key",
                resource_id=result.get("token") or result.get("key"),
                metadata={"name": name, "models": models, "monthly_budget_usd": monthly_budget_usd},
            )
            await session.commit()
    except Exception:
        logger.exception("Failed to append gateway key audit")
    return result


async def revoke_gateway_key(
    workspace_id: str, *, key: str, actor_id: str | None = None
) -> dict[str, Any]:
    """①凭据生命周期——吊销（撤销后网关侧立即拒绝该密钥流量）。"""
    result = await _admin_call("POST", "/key/delete", {"keys": [key], "key_aliases": []})
    try:
        from app.db.session_factory import session_factory
        from app.services.identity_service import append_audit_log

        async with session_factory.create_session() as session:
            await append_audit_log(
                session,
                workspace_id=workspace_id,
                actor_id=actor_id,
                action="model_gateway.key_revoked",
                resource_type="model_gateway_key",
                resource_id=key,
                metadata={},
            )
            await session.commit()
    except Exception:
        logger.exception("Failed to append gateway revoke audit")
    return result


async def update_gateway_key_models(
    workspace_id: str, *, key: str, allowed_models: list[str], actor_id: str | None = None
) -> dict[str, Any]:
    """③策略下发——更新密钥可用模型白名单（网关侧执行）。"""
    return await _admin_call("POST", "/key/update", {"key": key, "models": allowed_models})


async def get_gateway_key_usage(key: str) -> dict[str, Any]:
    """②用量回流（拉模式）——按密钥的 spend/usage（LiteLLM /key/info）。"""
    return await _admin_call("GET", "/key/info", None, params={"key": key})
