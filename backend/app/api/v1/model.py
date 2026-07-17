"""模型配置 API。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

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
from app.schemas.model import (
    ModelCatalogRequest,
    ModelCatalogResponse,
    ModelConfigRequest,
    ModelConfigResponse,
    ModelTestRequest,
    ModelTestResponse,
)
from app.services.model_service import ModelConfigService, test_model_connection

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


@router.get("/config")
async def get_model_config():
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
    _: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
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
        await session.commit()
        logger.info("Default llm saved: id=%s", config.id)
        return SaveConfigWrapper(config=_public_config_response(config))
    except Exception as e:
        await session.rollback()
        logger.warning("Save default llm failed: %s", str(e)[:100])
        raise
    finally:
        await session.close()


@router.get("/catalog")
async def get_model_catalog():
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
    _: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("PUT /model/catalog providers=%d", len(body.providers))
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        catalog = await service.save_catalog(body, workspace_id=current_workspace_id())
        await session.commit()
        return {"ok": True, "catalog": ModelCatalogResponse.model_validate(catalog)}
    except Exception:
        await session.rollback()
        logger.exception("Save model catalog failed")
        raise
    finally:
        await session.close()


@router.post("/providers/test", response_model=ModelTestResponse)
async def test_model(
    body: ModelTestRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /model/providers/test provider=%s type=%s model=%s", body.provider_id, body.model_type, body.model)

    # 当 api_key 为掩码值或空时，从数据库查询真实密钥
    api_key = body.api_key
    if is_masked_secret(api_key) or not api_key:
        session = session_factory.create_session()
        try:
            service = ModelConfigService(session)
            config = await service.resolve_config(
                model_type=body.model_type,
                workspace_id=current_workspace_id(),
                provider_id=body.provider_id,
                model=body.model,
            )
            if config and config.api_key:
                api_key = config.api_key
                logger.info("Resolved API key from DB for provider=%s model=%s", body.provider_id, body.model)
            await session.commit()
        except Exception:
            await session.rollback()
        finally:
            await session.close()

    ok, message = await test_model_connection(
        provider_id=body.provider_id,
        model_type=body.model_type,
        base_url=body.base_url,
        is_full_url=body.is_full_url,
        model=body.model,
        api_key=api_key,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
    )
    logger.info("Test result: ok=%s msg=%s", ok, message[:100])
    return ModelTestResponse(ok=ok, message=message)


# ── 设置默认模型 ──────────────────────────────────────────────────

class SetDefaultRequest(BaseModel):
    model_config = {"alias_generator": lambda name: ''.join(word.capitalize() if i else word for i, word in enumerate(name.split('_'))), "populate_by_name": True}
    model_id: str = Field(..., description="要设为默认的 model config id")
    model_type: str = Field(..., description="模型类型：llm / text-embedding / rerank")


@router.put("/catalog/default")
async def set_default_model(
    body: SetDefaultRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("credential.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """将指定模型设为该类型的默认模型，同时清除同类型其他模型的默认标记。"""
    logger.info("PUT /model/catalog/default model_id=%s type=%s", body.model_id, body.model_type)
    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        service = ModelConfigService(session)
        target = await service.get_config_by_id(body.model_id, workspace_id)
        if target is None:
            raise HTTPException(status_code=404, detail="模型配置不存在或不属于当前工作区")
        if target.model_type != body.model_type:
            raise HTTPException(status_code=400, detail="模型类型与目标配置不一致")

        await service._repo.clear_default_flags(body.model_type, workspace_id)
        target.is_default = True
        await session.flush()
        await session.commit()
        logger.info("Default model set: id=%s type=%s", body.model_id, body.model_type)

        # 返回更新后的 catalog
        catalog = await service.get_catalog(workspace_id=workspace_id)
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


# ── 获取可用 Rerank 模型列表 ──────────────────────────────────────────

class RerankModelItem(BaseModel):
    id: str
    name: str
    provider: str
    model: str
    is_default: bool = False


@router.get("/rerank-models")
async def get_rerank_models():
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
async def get_embedding_models():
    """获取系统中已配置的 embedding 模型列表，并自动标记默认模型。"""
    logger.info("GET /model/embedding-models")
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        configs = await service._repo.list_all(workspace_id=current_workspace_id())
        # 兼容两种类型名称："embedding" 和 "text-embedding"
        embedding_configs = [c for c in configs if (c.model_type == "embedding" or c.model_type == "text-embedding") and c.enabled]
        logger.info("Found %d embedding configs: %s", len(embedding_configs), [(c.provider_id, c.model, c.model_type) for c in embedding_configs])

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
