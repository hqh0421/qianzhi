from __future__ import annotations

from uuid import uuid4

from app.models.integration_installation import IntegrationInstallation
from app.repositories.integration_installation_repository import IntegrationInstallationRepository
from app.services.integration_catalog_service import get_catalog_item


class IntegrationInstallationService:
    """Manage workspace installation state without holding connection secrets."""

    def __init__(self, session):
        self._repo = IntegrationInstallationRepository(session)

    async def list_installations(self, workspace_id: str) -> list[IntegrationInstallation]:
        return await self._repo.list_all(workspace_id)

    async def get_installation(
        self,
        *,
        workspace_id: str,
        installation_id: str,
    ) -> IntegrationInstallation | None:
        return await self._repo.get(workspace_id, installation_id)

    async def install(
        self,
        *,
        workspace_id: str,
        plugin_id: str,
        installed_by: str | None,
    ) -> tuple[IntegrationInstallation, bool]:
        if get_catalog_item(plugin_id) is None:
            raise ValueError("不支持安装该插件")
        existing = await self._repo.get_by_plugin(workspace_id, plugin_id)
        if existing is not None:
            return existing, False
        record = await self._repo.create(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "plugin_id": plugin_id,
                "version": get_catalog_item(plugin_id).version,
                "status": "configuration_required",
                "enabled": True,
                "config": {},
                "installed_by": installed_by,
            }
        )
        return record, True

    async def set_enabled(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        enabled: bool,
    ) -> IntegrationInstallation:
        record = await self._repo.get(workspace_id, installation_id)
        if record is None:
            raise ValueError("插件安装记录不存在")
        record.enabled = enabled
        record.status = "configuration_required" if enabled else "disabled"
        return record

    async def uninstall(self, *, workspace_id: str, installation_id: str) -> bool:
        return await self._repo.delete(workspace_id, installation_id)
