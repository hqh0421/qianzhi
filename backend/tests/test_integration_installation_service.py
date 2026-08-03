from types import SimpleNamespace

import pytest

from app.services.integration_installation_service import IntegrationInstallationService


class FakeInstallationRepository:
    def __init__(self):
        self.rows: dict[tuple[str, str], SimpleNamespace] = {}

    async def list_all(self, workspace_id: str):
        return [row for (row_workspace_id, _), row in self.rows.items() if row_workspace_id == workspace_id]

    async def get(self, workspace_id: str, installation_id: str):
        return next(
            (
                row
                for (row_workspace_id, _), row in self.rows.items()
                if row_workspace_id == workspace_id and row.id == installation_id
            ),
            None,
        )

    async def get_by_plugin(self, workspace_id: str, plugin_id: str):
        return self.rows.get((workspace_id, plugin_id))

    async def create(self, payload: dict):
        row = SimpleNamespace(**payload)
        self.rows[(row.workspace_id, row.plugin_id)] = row
        return row

    async def delete(self, workspace_id: str, installation_id: str):
        row = await self.get(workspace_id, installation_id)
        if row is None:
            return False
        del self.rows[(workspace_id, row.plugin_id)]
        return True


def build_service() -> IntegrationInstallationService:
    service = IntegrationInstallationService(None)
    service._repo = FakeInstallationRepository()
    return service


@pytest.mark.asyncio
async def test_install_creates_a_workspace_scoped_configuration_record() -> None:
    service = build_service()

    record, created = await service.install(
        workspace_id="workspace-a",
        plugin_id="gmail",
        installed_by="user-a",
    )

    assert created is True
    assert record.plugin_id == "gmail"
    assert record.status == "configuration_required"
    assert record.enabled is True
    assert record.config == {}


@pytest.mark.asyncio
async def test_install_is_idempotent_per_workspace_and_isolated_between_workspaces() -> None:
    service = build_service()
    first, created = await service.install(workspace_id="workspace-a", plugin_id="feishu", installed_by="user-a")
    repeated, repeated_created = await service.install(workspace_id="workspace-a", plugin_id="feishu", installed_by="user-b")
    other_workspace, other_created = await service.install(workspace_id="workspace-b", plugin_id="feishu", installed_by="user-b")

    assert created is True
    assert repeated_created is False
    assert repeated.id == first.id
    assert other_created is True
    assert other_workspace.id != first.id


@pytest.mark.asyncio
async def test_status_changes_and_uninstall_are_workspace_scoped() -> None:
    service = build_service()
    record, _ = await service.install(workspace_id="workspace-a", plugin_id="dingtalk", installed_by="user-a")

    disabled = await service.set_enabled(
        workspace_id="workspace-a",
        installation_id=record.id,
        enabled=False,
    )
    assert disabled.status == "disabled"
    assert disabled.enabled is False
    assert await service.uninstall(workspace_id="workspace-b", installation_id=record.id) is False
    assert await service.uninstall(workspace_id="workspace-a", installation_id=record.id) is True


@pytest.mark.asyncio
async def test_install_rejects_plugins_missing_from_catalog() -> None:
    service = build_service()

    with pytest.raises(ValueError, match="不支持安装"):
        await service.install(workspace_id="workspace-a", plugin_id="unknown-plugin", installed_by="user-a")
