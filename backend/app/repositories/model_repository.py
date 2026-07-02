"""ModelConfig 仓储层。"""

import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.model_config import ModelConfig

logger = get_logger("repo.model")


class ModelConfigRepository:
    """ModelConfig 数据访问（对标 Dify Repository 模式）。"""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_all(self, tenant_id: str | None = None) -> list[ModelConfig]:
        stmt = select(ModelConfig).order_by(
            ModelConfig.model_type.asc(),
            ModelConfig.is_default.desc(),
            ModelConfig.created_at.desc(),
        )
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_default_by_type(self, model_type: str, tenant_id: str | None = None) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.model_type == model_type,
            ModelConfig.enabled.is_(True),
        ).order_by(ModelConfig.is_default.desc(), ModelConfig.updated_at.desc())
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def get_enabled_by_id(
        self,
        config_id: str,
        model_type: str | None = None,
        tenant_id: str | None = None,
    ) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.id == config_id,
            ModelConfig.enabled.is_(True),
        )
        if model_type:
            stmt = stmt.where(ModelConfig.model_type == model_type)
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_provider_model(
        self,
        provider_id: str,
        model: str,
        model_type: str | None = None,
        tenant_id: str | None = None,
    ) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.provider_id == provider_id,
            ModelConfig.model == model,
            ModelConfig.enabled.is_(True),
        )
        if model_type:
            stmt = stmt.where(ModelConfig.model_type == model_type)
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        stmt = stmt.order_by(ModelConfig.is_default.desc(), ModelConfig.updated_at.desc()).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        provider_id: str,
        model_type: str,
        name: str,
        base_url: str,
        is_full_url: bool,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
        is_default: bool,
        enabled: bool,
        tenant_id: str | None = None,
        context_window: int = 128000,
        thinking_mode: bool = False,
    ) -> ModelConfig:
        config = ModelConfig(
            id=str(uuid.uuid4()),
            provider_id=provider_id,
            model_type=model_type,
            name=name,
            base_url=base_url,
            is_full_url=is_full_url,
            model=model,
            api_key=api_key,
            temperature=temperature,
            max_tokens=max_tokens,
            context_window=context_window,
            thinking_mode=thinking_mode,
            is_default=is_default,
            enabled=enabled,
            tenant_id=tenant_id,
        )
        self._session.add(config)
        await self._session.flush()
        logger.info("Repo create: id=%s provider=%s type=%s model=%s", config.id, provider_id, model_type, model)
        return config

    async def upsert(
        self,
        existing: ModelConfig,
        provider_id: str,
        model_type: str,
        name: str,
        base_url: str,
        is_full_url: bool,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
        is_default: bool,
        enabled: bool,
        context_window: int = 128000,
        thinking_mode: bool = False,
    ) -> ModelConfig:
        """更新已有配置（保留 created_at，仅更新字段值）。"""
        existing.provider_id = provider_id
        existing.model_type = model_type
        existing.name = name
        existing.base_url = base_url
        existing.is_full_url = is_full_url
        existing.model = model
        existing.api_key = api_key
        existing.temperature = temperature
        existing.max_tokens = max_tokens
        existing.context_window = context_window
        existing.thinking_mode = thinking_mode
        existing.is_default = is_default
        existing.enabled = enabled
        await self._session.flush()
        return existing

    async def delete_by_ids(self, ids: list[str]) -> None:
        if not ids:
            return
        stmt = delete(ModelConfig).where(ModelConfig.id.in_(ids))
        await self._session.execute(stmt)

    async def delete_all(self, tenant_id: str | None = None) -> None:
        stmt = delete(ModelConfig)
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        await self._session.execute(stmt)

    async def clear_default_flags(self, model_type: str, tenant_id: str | None = None) -> None:
        stmt = (
            update(ModelConfig)
            .where(ModelConfig.model_type == model_type)
            .values(is_default=False)
        )
        if tenant_id:
            stmt = stmt.where(ModelConfig.tenant_id == tenant_id)
        await self._session.execute(stmt)
