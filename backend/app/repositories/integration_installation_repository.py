from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration_installation import IntegrationInstallation


class IntegrationInstallationRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_all(self, workspace_id: str) -> list[IntegrationInstallation]:
        result = await self._session.execute(
            select(IntegrationInstallation)
            .where(IntegrationInstallation.workspace_id == workspace_id)
            .order_by(IntegrationInstallation.updated_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, workspace_id: str, installation_id: str) -> IntegrationInstallation | None:
        result = await self._session.execute(
            select(IntegrationInstallation).where(
                IntegrationInstallation.workspace_id == workspace_id,
                IntegrationInstallation.id == installation_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_for_update(self, workspace_id: str, installation_id: str) -> IntegrationInstallation | None:
        result = await self._session.execute(
            select(IntegrationInstallation)
            .where(
                IntegrationInstallation.workspace_id == workspace_id,
                IntegrationInstallation.id == installation_id,
            )
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_by_plugin(self, workspace_id: str, plugin_id: str) -> IntegrationInstallation | None:
        result = await self._session.execute(
            select(IntegrationInstallation).where(
                IntegrationInstallation.workspace_id == workspace_id,
                IntegrationInstallation.plugin_id == plugin_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, payload: dict) -> IntegrationInstallation:
        row = IntegrationInstallation(**payload)
        self._session.add(row)
        await self._session.flush()
        return row

    async def delete(self, workspace_id: str, installation_id: str) -> bool:
        result = await self._session.execute(
            delete(IntegrationInstallation).where(
                IntegrationInstallation.workspace_id == workspace_id,
                IntegrationInstallation.id == installation_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
