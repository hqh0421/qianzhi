from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration_provider_config import IntegrationProviderConfig


class IntegrationProviderConfigRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_all(self, workspace_id: str) -> list[IntegrationProviderConfig]:
        result = await self._session.execute(
            select(IntegrationProviderConfig)
            .where(IntegrationProviderConfig.workspace_id == workspace_id)
            .order_by(IntegrationProviderConfig.provider.asc())
        )
        return list(result.scalars().all())

    async def get(self, workspace_id: str, provider: str) -> IntegrationProviderConfig | None:
        result = await self._session.execute(
            select(IntegrationProviderConfig).where(
                IntegrationProviderConfig.workspace_id == workspace_id,
                IntegrationProviderConfig.provider == provider,
            )
        )
        return result.scalar_one_or_none()

    async def upsert(self, payload: dict) -> IntegrationProviderConfig:
        row = await self.get(str(payload["workspace_id"]), str(payload["provider"]))
        if row is None:
            row = IntegrationProviderConfig(**payload)
            self._session.add(row)
        else:
            row.client_id = payload["client_id"]
            row.client_secret = payload["client_secret"]
            row.authorization_mode = payload["authorization_mode"]
            row.enabled = payload["enabled"]
        await self._session.flush()
        return row
