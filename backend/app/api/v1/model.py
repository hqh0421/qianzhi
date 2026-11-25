"""模型配置 API。"""

import asyncio
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.libs.encryption import is_masked_secret, mask_secret
from app.libs.logging import get_logger
from app.models.identity import Workspace
from app.models.model_config import ModelConfig
from app.schemas.model import (
    AgentModelPolicy,
    AgentModelPolicyResponse,
    MarketplaceSyncResponse,
    ModelCatalogRequest,
    ModelCatalogResponse,
    ModelConfigRequest,
    ModelConfigResponse,
    ModelEnabledRequest,
    ModelPresetsResponse,
    ModelTestRequest,
    ModelTestResponse,
)
from app.services import identity_service
from app.services.model_service import (
    ModelCatalogConflictError,
    ModelConfigService,
    test_model_connection,
    test_model_multimodal,
)
from app.services.resource_impact_service import ResourceImpactService

logger = get_logger("api.model")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


# ── Response wrappers ──────────────────────────────────────────────────


class ConfigWrapper(BaseModel):
    config: ModelConfigResponse | None = None


class SaveConfigWrapper(BaseModel):
    ok: bool = True
    config: ModelConfigResponse | None = None


def _default_config_response() -> ModelConfigResponse:
    return ModelConfigResponse(
        id="",
        provider_id="mock",
        model_type="llm",
        name="mock-deepseek-chat",
        base_url="local://mock",
        model="mock-deepseek-chat",
        api_key="",
        temperature=0.7,
        max_tokens=12000,
        is_default=True,
        enabled=True,
    )


def _public_config_response(config) -> ModelConfigResponse:
    payload = ModelConfigResponse.model_validate(config).model_dump()
    payload["api_key"] = mask_secret(config.api_key)
    return ModelConfigResponse.model_validate(payload)


def _same_endpoint(left: str, right: str) -> bool:
    """Compare saved endpoints without treating a trailing slash as a change."""
    return left.strip().rstrip("/") == right.strip().rstrip("/")


@router.get("/config")
async def get_model_config(
    _: WorkspaceContext = Depends(require_workspace_capability("model.read")),
):
    logger.info("GET /model/config")
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(workspace_id=current_workspace_id())
        await session.commit()
        if config:
            logger.info("Default llm loaded: provider=%s model=%s", config.provider_id, config.model)
            return ConfigWrapper(config=_public_config_response(config))
    except Exception as e:
        await session.rollback()
        logger.warning("Load default llm failed: %s", str(e)[:100])
    finally:
        await session.close()

    return ConfigWrapper(config=_default_config_response())


@router.post("/config")
async def save_model_config(
    body: ModelConfigRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /model/config provider=%s model=%s", body.provider_id, body.model)
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.save_config(
            provider_id=body.provider_id,
            base_url=body.base_url,
            model=body.model,
            api_key=body.api_key,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            workspace_id=current_workspace_id(),
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="model.config.saved",
            resource_type="model_config",
            resource_id=config.id,
            metadata={"provider": config.provider_id, "model": config.model, "modelType": config.model_type},
        )
        await session.commit()
        logger.info("Default llm saved: id=%s", config.id)
        return SaveConfigWrapper(config=_public_config_response(config))
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as e:
        await session.rollback()
        logger.warning("Save default llm failed: %s", str(e)[:100])
        raise
    finally:
        await session.close()


@router.get("/catalog")
async def get_model_catalog(
    _: WorkspaceContext = Depends(require_workspace_capability("model.read")),
):
    logger.info("GET /model/catalog")
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        catalog = await service.get_catalog(workspace_id=current_workspace_id())
        await session.commit()
        return {"catalog": ModelCatalogResponse.model_validate(catalog)}
    except Exception:
        await session.rollback()
        logger.exception("Load model catalog failed")
        raise
    finally:
        await session.close()


@router.put("/catalog")
async def save_model_catalog(
    body: ModelCatalogRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("PUT /model/catalog providers=%d", len(body.providers))
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        catalog = await service.save_catalog(body, workspace_id=current_workspace_id())
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="model.catalog.saved",
            resource_type="model_catalog",
            metadata={"providerCount": len(body.providers)},
        )
        await session.commit()
        return {"ok": True, "catalog": ModelCatalogResponse.model_validate(catalog)}
    except ModelCatalogConflictError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="模型目录存在唯一性冲突，请刷新后重试") from exc
    except Exception:
        await session.rollback()
        logger.exception("Save model catalog failed")
        raise
    finally:
        await session.close()


@router.get("/catalog/presets/{provider_id}")
async def get_marketplace_presets(
    provider_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("model.read")),
):
    """模型市场预设清单：models.dev 定时同步的全局可选模型（只读）。"""
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", provider_id):
        raise HTTPException(status_code=422, detail="非法的供应商标识")
    from app.services.model_marketplace_sync_service import get_provider_presets

    logger.info("GET /model/catalog/presets/%s", provider_id)
    data = await get_provider_presets(provider_id)
    return {"presets": ModelPresetsResponse.model_validate(data)}


@router.post("/catalog/presets/sync")
async def sync_marketplace_presets(
    context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """手动触发一次模型市场目录同步（拉取 models.dev 快照并整体替换全局清单）。"""
    from app.services.model_marketplace_sync_service import run_marketplace_sync_once

    logger.info("POST /model/catalog/presets/sync")
    session = session_factory.create_session()
    try:
        stats = await run_marketplace_sync_once()
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="model.marketplace.synced",
            resource_type="model_marketplace",
            metadata={
                "ok": stats["ok"],
                "channel": stats["channel"],
                "providerCount": stats["provider_count"],
                "modelCount": stats["model_count"],
            },
        )
        await session.commit()
    except Exception:
        await session.rollback()
        logger.exception("Marketplace sync audit log failed")
        raise
    finally:
        await session.close()
    if not stats["ok"]:
        raise HTTPException(status_code=502, detail=f"模型市场同步失败：{stats['error'][:200]}")
    return {"sync": MarketplaceSyncResponse.model_validate(stats)}


@router.get("/agent-policy", response_model=AgentModelPolicyResponse)
async def get_agent_model_policy(
    _: WorkspaceContext = Depends(require_workspace_capability("model.read")),
):
    session = session_factory.create_session()
    try:
        workspace = await session.get(Workspace, current_workspace_id())
        return AgentModelPolicyResponse(
            policy=AgentModelPolicy.model_validate((workspace.agent_model_policy if workspace else {}) or {})
        )
    finally:
        await session.close()


@router.put("/agent-policy", response_model=AgentModelPolicyResponse)
async def save_agent_model_policy(
    body: AgentModelPolicy,
    context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    workspace_id = current_workspace_id()
    try:
        workspace = await session.get(Workspace, workspace_id)
        if workspace is None:
            raise HTTPException(status_code=404, detail="工作区不存在")
        selected_ids = {
            value for value in (
                body.main_model_id,
                body.planner_model_id,
                body.executor_model_id,
                body.reviewer_model_id,
            ) if value
        }
        if selected_ids:
            rows = (await session.execute(
                select(ModelConfig.id).where(
                    ModelConfig.workspace_id == workspace_id,
                    ModelConfig.model_type == "llm",
                    ModelConfig.enabled.is_(True),
                    ModelConfig.id.in_(selected_ids),
                )
            )).scalars().all()
            if set(rows) != selected_ids:
                raise HTTPException(status_code=422, detail="职责模型必须是当前工作区已启用的 LLM")
        workspace.agent_model_policy = body.model_dump(mode="json")
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=context.user.id if context.user else None,
            action="model.agent_policy.saved",
            resource_type="workspace",
            resource_id=workspace_id,
            metadata={
                "configuredRoles": sum(bool(value) for value in selected_ids),
                "retryLimit": body.hard_gate_retry_limit,
            },
        )
        await session.commit()
        return AgentModelPolicyResponse(policy=body)
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Save agent model policy failed")
        raise
    finally:
        await session.close()


@router.post("/providers/test", response_model=ModelTestResponse)
async def test_model(
    body: ModelTestRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info(
        "POST /model/providers/test provider=%s type=%s model=%s",
        body.provider_id,
        body.model_type,
        body.model,
    )

    # 当 api_key 为掩码值或空时，从数据库查询真实密钥
    api_key = body.api_key
    if is_masked_secret(api_key) or not api_key:
        session = session_factory.create_session()
        saved_endpoint: tuple[str, bool] | None = None
        resolved_saved_secret = False
        try:
            service = ModelConfigService(session)
            config = await service.get_exact_config(
                model_type=body.model_type,
                workspace_id=current_workspace_id(),
                provider_id=body.provider_id,
                model=body.model,
            )
            if config:
                saved_endpoint = (config.base_url, config.is_full_url)
                if config.api_key:
                    api_key = config.api_key
                    resolved_saved_secret = True
                    logger.info("Resolved API key from DB for provider=%s model=%s", body.provider_id, body.model)
            if not api_key or is_masked_secret(api_key):
                provider = await service.get_provider_config(body.provider_id, current_workspace_id())
                if provider:
                    saved_endpoint = saved_endpoint or (
                        provider.credential_base_url,
                        provider.credential_full_url,
                    )
                    if provider.credential_api_key:
                        api_key = provider.credential_api_key
                        resolved_saved_secret = True
                        logger.info("Resolved provider API key from DB for provider=%s", body.provider_id)
            if (
                resolved_saved_secret
                and saved_endpoint
                and (not _same_endpoint(body.base_url, saved_endpoint[0]) or body.is_full_url != saved_endpoint[1])
            ):
                raise HTTPException(
                    status_code=400,
                    detail="使用已保存密钥时，测试地址必须与已保存配置一致；如需测试新地址，请重新输入完整 API Key",
                )
            await session.commit()
        except HTTPException:
            await session.rollback()
            raise
        except Exception as exc:
            await session.rollback()
            logger.exception("Resolve model test credential failed: provider=%s", body.provider_id)
            raise HTTPException(status_code=500, detail="读取已保存的模型凭据失败") from exc
        finally:
            await session.close()

    ok = False
    message = "连接测试失败"
    thinking_disabled = False
    multimodal_disabled = False
    try:
        async with asyncio.timeout(45):
            ok, message = await test_model_connection(
                provider_id=body.provider_id,
                model_type=body.model_type,
                base_url=body.base_url,
                is_full_url=body.is_full_url,
                model=body.model,
                api_key=api_key,
                temperature=body.temperature,
                max_tokens=body.max_tokens,
                thinking_mode=body.thinking_mode,
            )
            if not ok and body.thinking_mode:
                # 首次测试失败且开启了 thinking，尝试关闭 thinking 后重测，确认是否为 thinking 参数导致失败
                ok_retry, message_retry = await test_model_connection(
                    provider_id=body.provider_id,
                    model_type=body.model_type,
                    base_url=body.base_url,
                    is_full_url=body.is_full_url,
                    model=body.model,
                    api_key=api_key,
                    temperature=body.temperature,
                    max_tokens=body.max_tokens,
                    thinking_mode=False,
                )
                if ok_retry:
                    ok = True
                    message = f"{message_retry}（该模型不支持 Thinking 模式，已自动关闭。）"
                    thinking_disabled = True
                    if body.model_id:
                        disable_session = session_factory.create_session()
                        try:
                            service = ModelConfigService(disable_session)
                            await service.disable_model_thinking(body.model_id, current_workspace_id())
                            await disable_session.commit()
                            logger.info("Auto disabled thinking_mode for model_id=%s", body.model_id)
                        except Exception:
                            await disable_session.rollback()
                            logger.exception("Auto disable thinking_mode failed: model_id=%s", body.model_id)
                        finally:
                            await disable_session.close()
            if ok and body.model_type == "llm" and body.multimodal_enabled:
                multimodal_ok, multimodal_message = await test_model_multimodal(
                    provider_id=body.provider_id,
                    base_url=body.base_url,
                    is_full_url=body.is_full_url,
                    model=body.model,
                    api_key=api_key,
                )
                if multimodal_ok:
                    message = f"{message} {multimodal_message}"
                else:
                    multimodal_disabled = True
                    message = f"{message}（{multimodal_message} 已自动关闭多模态能力。）"
                    if body.model_id:
                        disable_session = session_factory.create_session()
                        try:
                            service = ModelConfigService(disable_session)
                            await service.disable_model_multimodal(body.model_id, current_workspace_id())
                            await disable_session.commit()
                            logger.info("Auto disabled multimodal for model_id=%s", body.model_id)
                        except Exception:
                            await disable_session.rollback()
                            logger.exception("Auto disable multimodal failed: model_id=%s", body.model_id)
                        finally:
                            await disable_session.close()
    except TimeoutError:
        ok, message = False, "连接测试超时（45 秒），请检查模型服务地址和网络。"
    logger.info("Test result: ok=%s thinking_disabled=%s msg=%s", ok, thinking_disabled, message[:100])
    return ModelTestResponse(
        ok=ok,
        message=message,
        thinking_disabled=thinking_disabled,
        multimodal_disabled=multimodal_disabled,
    )


# ── 设置默认模型 ──────────────────────────────────────────────────


class SetDefaultRequest(BaseModel):
    model_config = {
        "alias_generator": lambda name: "".join(
            word.capitalize() if index else word for index, word in enumerate(name.split("_"))
        ),
        "populate_by_name": True,
    }
    model_id: str = Field(
        default="", max_length=100, description="要设为默认的 model config id；空字符串表示清除可选类型默认值"
    )
    model_type: str = Field(
        ...,
        pattern="^(llm|text-embedding|rerank|image-generation|video-generation|tts)$",
        description="模型类型：llm / text-embedding / rerank / image-generation / video-generation / tts",
    )


@router.put("/catalog/default")
async def set_default_model(
    body: SetDefaultRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """设置默认模型；Embedding/Rerank 可传空 modelId 清除默认值。"""
    logger.info("PUT /model/catalog/default model_id=%s type=%s", body.model_id, body.model_type)
    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        service = ModelConfigService(session)
        target = None
        if body.model_id:
            target = await service.set_default_model(body.model_id, body.model_type, workspace_id)
            if target is None:
                raise HTTPException(status_code=404, detail="模型配置不存在或不属于当前工作区")
        else:
            if body.model_type == "llm":
                raise HTTPException(status_code=400, detail="LLM 默认模型不能为空")
            await service.clear_default_model(body.model_type, workspace_id)
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=context.user.id if context.user else None,
            action="model.default.changed",
            resource_type="model_config",
            resource_id=target.id if target else None,
            metadata={"modelType": body.model_type, "cleared": not bool(body.model_id)},
        )
        catalog = await service.get_catalog(workspace_id=workspace_id)
        await session.commit()
        logger.info("Default model updated: id=%s type=%s", body.model_id or "<cleared>", body.model_type)
        return {"ok": True, "catalog": ModelCatalogResponse.model_validate(catalog)}
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Set default model failed")
        raise
    finally:
        await session.close()


@router.patch("/catalog/models/{model_id}/enabled")
async def set_model_enabled(
    model_id: str,
    body: ModelEnabledRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """Enable or disable a model without rewriting the entire catalog.

    This mirrors the instance-model status operation in RAGFlow and keeps a
    disabled model out of runtime resolution immediately.
    """
    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        service = ModelConfigService(session)
        if not body.enabled:
            impact = await ResourceImpactService(session).model_impact(workspace_id, model_id)
            if impact["count"] and body.impact_hash != impact["impactHash"]:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "resource_impact_confirmation_required", "impact": impact},
                )
        config = await service.set_model_enabled(model_id, workspace_id, body.enabled)
        if config is None:
            raise HTTPException(status_code=404, detail="模型配置不存在或不属于当前工作区")
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=context.user.id if context.user else None,
            action="model.status.changed",
            resource_type="model_config",
            resource_id=config.id,
            metadata={"enabled": config.enabled, "provider": config.provider_id, "modelType": config.model_type},
        )
        catalog = await service.get_catalog(workspace_id)
        await session.commit()
        return {
            "ok": True,
            "id": config.id,
            "enabled": config.enabled,
            "catalog": ModelCatalogResponse.model_validate(catalog),
        }
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Set model enabled failed: %s", model_id)
        raise
    finally:
        await session.close()


@router.get("/catalog/models/{model_id}/impact")
async def get_model_impact(
    model_id: str,
    _context: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
):
    session = session_factory.create_session()
    try:
        return await ResourceImpactService(session).model_impact(current_workspace_id(), model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


# ── 获取可用 Rerank 模型列表 ──────────────────────────────────────────


class RerankModelItem(BaseModel):
    id: str
    name: str
    provider: str
    model: str
    is_default: bool = False


@router.get("/rerank-models")
async def get_rerank_models(
    _: WorkspaceContext = Depends(require_workspace_capability("model.read")),
):
    """获取系统中已配置的 rerank 模型列表，并自动标记默认模型。"""
    logger.info("GET /model/rerank-models")
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        # 获取所有启用的 rerank 模型
        configs = await service._repo.list_all(workspace_id=current_workspace_id())
        rerank_configs = [c for c in configs if c.model_type == "rerank" and c.enabled]

        models = [
            RerankModelItem(
                id=c.id,
                name=c.name or f"{c.provider_id}/{c.model}",
                provider=c.provider_id,
                model=c.model,
                is_default=c.is_default,
            )
            for c in rerank_configs
        ]

        # 如果没有默认模型，自动选择第一个
        if models and not any(m.is_default for m in models):
            models[0].is_default = True

        return {"models": models}
    except Exception:
        await session.rollback()
        logger.exception("Get rerank models failed")
        raise
    finally:
        await session.close()


# ── 获取可用 Embedding 模型列表 ──────────────────────────────────────────


@router.get("/embedding-models")
async def get_embedding_models(
    _: WorkspaceContext = Depends(require_workspace_capability("model.read")),
):
    """获取系统中已配置的 embedding 模型列表，并自动标记默认模型。"""
    logger.info("GET /model/embedding-models")
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        configs = await service._repo.list_all(workspace_id=current_workspace_id())
        # 兼容两种类型名称："embedding" 和 "text-embedding"
        embedding_configs = [
            config for config in configs if config.model_type in {"embedding", "text-embedding"} and config.enabled
        ]
        logger.info(
            "Found %d embedding configs: %s",
            len(embedding_configs),
            [(config.provider_id, config.model, config.model_type) for config in embedding_configs],
        )

        models = [
            RerankModelItem(
                id=c.id,
                name=c.name or f"{c.provider_id}/{c.model}",
                provider=c.provider_id,
                model=c.model,
                is_default=c.is_default,
            )
            for c in embedding_configs
        ]

        if models and not any(m.is_default for m in models):
            models[0].is_default = True

        return {"models": models}
    except Exception:
        await session.rollback()
        logger.exception("Get embedding models failed")
        raise
    finally:
        await session.close()
