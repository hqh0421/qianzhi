"""模型配置 API（对标 Dify Controller 层：薄路由 + 统一 session 生命周期）。

数据库可用时从 PostgreSQL 读写，不可用时回退到 data/model-config.json 文件。
"""

import json
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.model import (
    ModelConfigRequest,
    ModelConfigResponse,
    ModelTestRequest,
    ModelTestResponse,
)
from app.services.model_service import ModelConfigService, test_model_connection

logger = get_logger("api.model")
router = APIRouter()

# 文件回退路径
_DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data"
_CONFIG_PATH = _DATA_DIR / "model-config.json"


# ── Response wrappers ──────────────────────────────────────────────────

class ConfigWrapper(BaseModel):
    config: ModelConfigResponse | None = None


class SaveConfigWrapper(BaseModel):
    ok: bool = True
    config: ModelConfigResponse | None = None


# ── File fallback helpers ──────────────────────────────────────────────

def _default_config_response() -> ModelConfigResponse:
    return ModelConfigResponse(
        id="",
        provider_id="mock",
        base_url="local://mock",
        model="mock-deepseek-chat",
        api_key="",
        temperature=0.7,
        max_tokens=80000,
    )


def _read_config_file() -> dict | None:
    if not _CONFIG_PATH.exists():
        return None
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_config_file(data: dict) -> None:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    _CONFIG_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _file_to_response(data: dict) -> ModelConfigResponse:
    return ModelConfigResponse(
        id="file",
        provider_id=data.get("providerId", "mock"),
        base_url=data.get("baseUrl", "local://mock"),
        model=data.get("model", "mock-deepseek-chat"),
        api_key=data.get("apiKey", ""),
        temperature=data.get("temperature", 0.7),
        max_tokens=data.get("maxTokens", 1600),
    )


# ── Routes ─────────────────────────────────────────────────────────────

@router.get("/config")
async def get_model_config():
    logger.info("GET /model/config")

    # 尝试数据库
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config()
        await session.commit()
        if config:
            logger.info("Config loaded from DB: provider=%s model=%s", config.provider_id, config.model)
            return ConfigWrapper(config=ModelConfigResponse.model_validate(config))
    except Exception as e:
        await session.rollback()
        logger.warning("DB read failed: %s", str(e)[:100])
    finally:
        await session.close()

    # 回退到文件
    data = _read_config_file()
    if data:
        logger.info("Config loaded from file: provider=%s model=%s", data.get("providerId"), data.get("model"))
        return ConfigWrapper(config=_file_to_response(data))

    logger.info("No config found, returning default")
    return ConfigWrapper(config=_default_config_response())


@router.post("/config")
async def save_model_config(body: ModelConfigRequest):
    logger.info("POST /model/config provider=%s model=%s", body.provider_id, body.model)

    # 尝试数据库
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
        logger.info("Config saved to DB: id=%s", config.id)
        return SaveConfigWrapper(config=ModelConfigResponse.model_validate(config))
    except Exception as e:
        await session.rollback()
        logger.warning("DB write failed: %s", str(e)[:100])
    finally:
        await session.close()

    # 回退到文件
    data = {
        "providerId": body.provider_id,
        "baseUrl": body.base_url,
        "model": body.model,
        "apiKey": body.api_key,
        "temperature": body.temperature,
        "maxTokens": body.max_tokens,
    }
    _write_config_file(data)
    logger.info("Config saved to file")
    return SaveConfigWrapper(config=_file_to_response(data))


@router.post("/providers/test", response_model=ModelTestResponse)
async def test_model(body: ModelTestRequest):
    logger.info("POST /model/providers/test provider=%s model=%s", body.provider_id, body.model)
    ok, message = await test_model_connection(
        provider_id=body.provider_id,
        base_url=body.base_url,
        model=body.model,
        api_key=body.api_key,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
    )
    logger.info("Test result: ok=%s msg=%s", ok, message[:100])
    return ModelTestResponse(ok=ok, message=message)
