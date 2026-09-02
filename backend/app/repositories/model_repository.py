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

    async def list_all(self, workspace_id: str) -> list[ModelConfig]:
        stmt = select(ModelConfig).order_by(
            ModelConfig.model_type.asc(),
            ModelConfig.is_default.desc(),
            ModelConfig.created_at.desc(),
        ).where(ModelConfig.workspace_id == workspace_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_default_by_type(self, model_type: str, workspace_id: str) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.model_type == model_type,
            ModelConfig.enabled.is_(True),
            ModelConfig.workspace_id == workspace_id,
        ).order_by(ModelConfig.is_default.desc(), ModelConfig.updated_at.desc())
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def get_explicit_default_by_type(self, model_type: str, workspace_id: str) -> ModelConfig | None:
        result = await self._session.execute(
            select(ModelConfig).where(
                ModelConfig.model_type == model_type,
                ModelConfig.is_default.is_(True),
                ModelConfig.enabled.is_(True),
                ModelConfig.workspace_id == workspace_id,
            )
        )
        return result.scalars().first()

    async def get_first_enabled_by_type(self, model_type: str, workspace_id: str) -> ModelConfig | None:
        result = await self._session.execute(
            select(ModelConfig)
            .where(
                ModelConfig.model_type == model_type,
                ModelConfig.enabled.is_(True),
                ModelConfig.workspace_id == workspace_id,
            )
            .order_by(ModelConfig.updated_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_enabled_by_id(
        self,
        config_id: str,
        workspace_id: str,
        model_type: str | None = None,
    ) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.id == config_id,
            ModelConfig.enabled.is_(True),
            ModelConfig.workspace_id == workspace_id,
        )
        if model_type:
            stmt = stmt.where(ModelConfig.model_type == model_type)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_provider_model(
        self,
        provider_id: str,
        model: str,
        workspace_id: str,
        model_type: str | None = None,
    ) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.provider_id == provider_id,
            ModelConfig.model == model,
            ModelConfig.enabled.is_(True),
            ModelConfig.workspace_id == workspace_id,
        )
        if model_type:
            stmt = stmt.where(ModelConfig.model_type == model_type)
        stmt = stmt.order_by(ModelConfig.is_default.desc(), ModelConfig.updated_at.desc()).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_any_by_provider_model(
        self,
        provider_id: str,
        model: str,
        workspace_id: str,
        model_type: str,
    ) -> ModelConfig | None:
        result = await self._session.execute(
            select(ModelConfig).where(
                ModelConfig.provider_id == provider_id,
                ModelConfig.model == model,
                ModelConfig.model_type == model_type,
                ModelConfig.workspace_id == workspace_id,
            )
        )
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
        workspace_id: str,
        context_window: int = 128000,
        thinking_mode: bool = False,
        multimodal_enabled: bool = False,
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
            multimodal_enabled=multimodal_enabled,
            is_default=is_default,
            enabled=enabled,
            workspace_id=workspace_id,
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
        multimodal_enabled: bool = False,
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
        existing.multimodal_enabled = multimodal_enabled
        existing.is_default = is_default
        existing.enabled = enabled
        await self._session.flush()
        return existing

    async def delete_by_ids(self, ids: list[str], workspace_id: str) -> None:
        if not ids:
            return
        stmt = delete(ModelConfig).where(
            ModelConfig.id.in_(ids),
            ModelConfig.workspace_id == workspace_id,
        )
        await self._session.execute(stmt)

    async def delete_all(self, workspace_id: str) -> None:
        stmt = delete(ModelConfig).where(ModelConfig.workspace_id == workspace_id)
        await self._session.execute(stmt)

    async def clear_default_flags(self, model_type: str, workspace_id: str) -> None:
        stmt = (
            update(ModelConfig)
            .where(
                ModelConfig.model_type == model_type,
                ModelConfig.workspace_id == workspace_id,
            )
            .values(is_default=False)
        )
        await self._session.execute(stmt)

    async def set_enabled(self, config_id: str, workspace_id: str, enabled: bool) -> ModelConfig | None:
        config = await self.get_enabled_by_id(config_id, workspace_id) if enabled else None
        if config is None:
            stmt = select(ModelConfig).where(
                ModelConfig.id == config_id,
                ModelConfig.workspace_id == workspace_id,
            )
            result = await self._session.execute(stmt)
            config = result.scalar_one_or_none()
        if config is None:
            return None
        config.enabled = enabled
        if not enabled:
            config.is_default = False
        await self._session.flush()
        return config

    async def set_thinking_mode(self, config_id: str, workspace_id: str, thinking_mode: bool) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.id == config_id,
            ModelConfig.workspace_id == workspace_id,
        )
        result = await self._session.execute(stmt)
        config = result.scalar_one_or_none()
        if config is None:
            return None
        config.thinking_mode = thinking_mode
        await self._session.flush()
        return config

    async def set_multimodal_enabled(self, config_id: str, workspace_id: str, enabled: bool) -> ModelConfig | None:
        stmt = select(ModelConfig).where(
            ModelConfig.id == config_id,
            ModelConfig.workspace_id == workspace_id,
        )
        result = await self._session.execute(stmt)
        config = result.scalar_one_or_none()
        if config is None:
            return None
        config.multimodal_enabled = enabled
        await self._session.flush()
        return config
