"""ModelConfig 仓储层：封装所有 ORM 查询操作。"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.model_config import ModelConfig

logger = get_logger("repo.model")


class ModelConfigRepository:
    """ModelConfig 数据访问（对标 Dify Repository 模式）。"""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_latest(self, tenant_id: str | None = None) -> ModelConfig | None:
        stmt = select(ModelConfig).order_by(ModelConfig.created_at.desc())
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        config = result.scalars().first()
        if config:
            logger.info("Repo get_latest: id=%s provider=%s model=%s", config.id, config.provider_id, config.model)
        else:
            logger.info("Repo get_latest: no config found")
        return config

    async def create(
        self,
        provider_id: str,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
        tenant_id: str | None = None,
    ) -> ModelConfig:
        config = ModelConfig(
            id=str(uuid.uuid4()),
            provider_id=provider_id,
            base_url=base_url,
            model=model,
            api_key=api_key,
            temperature=temperature,
            max_tokens=max_tokens,
            tenant_id=tenant_id,
        )
        self._session.add(config)
        await self._session.flush()
        logger.info("Repo create: id=%s provider=%s model=%s", config.id, provider_id, model)
        return config

    async def update(
        self,
        config: ModelConfig,
        provider_id: str,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
    ) -> ModelConfig:
        config.provider_id = provider_id
        config.base_url = base_url
        config.model = model
        config.api_key = api_key
        config.temperature = temperature
        config.max_tokens = max_tokens
        await self._session.flush()
        logger.info("Repo update: id=%s provider=%s model=%s", config.id, provider_id, model)
        return config
