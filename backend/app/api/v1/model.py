"""模型配置 API。"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.db.session_factory import session_factory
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
router = APIRouter()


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
        max_tokens=80000,
        is_default=True,
        enabled=True,
    )


@router.get("/config")
async def get_model_config():
    logger.info("GET /model/config")
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config()
        await session.commit()
        if config:
            logger.info("Default llm loaded: provider=%s model=%s", config.provider_id, config.model)
            return ConfigWrapper(config=ModelConfigResponse.model_validate(config))
    except Exception as e:
        await session.rollback()
        logger.warning("Load default llm failed: %s", str(e)[:100])
    finally:
        await session.close()

    return ConfigWrapper(config=_default_config_response())


@router.post("/config")
async def save_model_config(body: ModelConfigRequest):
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
        )
        await session.commit()
        logger.info("Default llm saved: id=%s", config.id)
        return SaveConfigWrapper(config=ModelConfigResponse.model_validate(config))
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
        catalog = await service.get_catalog()
        await session.commit()
        return {"catalog": ModelCatalogResponse.model_validate(catalog)}
    except Exception:
        await session.rollback()
        logger.exception("Load model catalog failed")
        raise
    finally:
        await session.close()


@router.put("/catalog")
async def save_model_catalog(body: ModelCatalogRequest):
    logger.info("PUT /model/catalog providers=%d", len(body.providers))
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        catalog = await service.save_catalog(body)
        await session.commit()
        return {"ok": True, "catalog": ModelCatalogResponse.model_validate(catalog)}
    except Exception:
        await session.rollback()
        logger.exception("Save model catalog failed")
        raise
    finally:
        await session.close()


@router.post("/providers/test", response_model=ModelTestResponse)
async def test_model(body: ModelTestRequest):
    logger.info("POST /model/providers/test provider=%s type=%s model=%s", body.provider_id, body.model_type, body.model)
    ok, message = await test_model_connection(
        provider_id=body.provider_id,
        model_type=body.model_type,
        base_url=body.base_url,
        is_full_url=body.is_full_url,
        model=body.model,
        api_key=body.api_key,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
    )
    logger.info("Test result: ok=%s msg=%s", ok, message[:100])
    return ModelTestResponse(ok=ok, message=message)
