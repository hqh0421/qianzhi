"""Workspace-scoped model provider instance persistence."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.model_config import ModelProviderConfig


class ModelProviderConfigRepository:
    """Persist provider metadata and inherited credentials per workspace."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_all(self, workspace_id: str) -> list[ModelProviderConfig]:
        result = await self._session.execute(
            select(ModelProviderConfig)
            .where(ModelProviderConfig.workspace_id == workspace_id)
            .order_by(ModelProviderConfig.created_at.asc())
        )
        return list(result.scalars().all())

    async def get(self, provider_id: str, workspace_id: str) -> ModelProviderConfig | None:
        result = await self._session.execute(
            select(ModelProviderConfig).where(
                ModelProviderConfig.provider_id == provider_id,
                ModelProviderConfig.workspace_id == workspace_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert(
        self,
        *,
        provider_id: str,
        workspace_id: str,
        name: str,
        description: str,
        short_label: str,
        vendor: str,
        supported_types: list[str],
        credential_base_url: str,
        credential_full_url: bool,
        credential_api_key: str,
        docs_url: str,
    ) -> ModelProviderConfig:
        provider = await self.get(provider_id, workspace_id)
        if provider is None:
            provider = ModelProviderConfig(provider_id=provider_id, workspace_id=workspace_id, name=name)
            self._session.add(provider)
        provider.name = name
        provider.description = description
        provider.short_label = short_label
        provider.vendor = vendor
        provider.supported_types = supported_types
        provider.credential_base_url = credential_base_url
        provider.credential_full_url = credential_full_url
        provider.credential_api_key = credential_api_key
        provider.docs_url = docs_url
        await self._session.flush()
        return provider

    async def delete_missing(self, workspace_id: str, provider_ids: set[str]) -> None:
        stmt = delete(ModelProviderConfig).where(ModelProviderConfig.workspace_id == workspace_id)
        if provider_ids:
            stmt = stmt.where(ModelProviderConfig.provider_id.not_in(provider_ids))
        await self._session.execute(stmt)
