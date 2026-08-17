from types import SimpleNamespace

import pytest

from app.services.integration_installation_service import IntegrationInstallationService


class FakeInstallationRepository:
    def __init__(self):
        self.rows: dict[tuple[str, str], SimpleNamespace] = {}
        self.locked_ids: list[str] = []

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

    async def get_for_update(self, workspace_id: str, installation_id: str):
        self.locked_ids.append(installation_id)
        return await self.get(workspace_id, installation_id)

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
    repeated, repeated_created = await service.install(
        workspace_id="workspace-a", plugin_id="feishu", installed_by="user-b"
    )
    other_workspace, other_created = await service.install(
        workspace_id="workspace-b", plugin_id="feishu", installed_by="user-b"
    )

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


class FakeScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


class FakeRowsResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, results):
        self._results = list(results)

    async def execute(self, _statement):
        return self._results.pop(0)


@pytest.mark.asyncio
async def test_upgrade_preview_reports_privilege_diff_and_requires_fresh_impact() -> None:
    service = build_service()
    record, _ = await service.install(workspace_id="workspace-a", plugin_id="gmail", installed_by="user-a")
    record.version = "0.9.0"

    async def fake_impact(**_kwargs):
        return {
            "installation_id": record.id,
            "plugin_id": "gmail",
            "connection_count": 1,
            "enabled_action_count": 2,
            "workflow_count": 1,
            "resources": [],
            "impact_hash": "a" * 64,
        }

    service.get_impact = fake_impact
    preview = await service.preview_upgrade(workspace_id="workspace-a", installation_id=record.id)

    assert preview["update_available"] is True
    assert preview["target_version"] == "1.0.0"
    assert preview["diff"]["risk_level"] == "high"
    assert preview["diff"]["review_required"] is True
    assert preview["diff"]["added_actions"] == ["gmail.create_draft", "gmail.send_message"]
    assert "https://www.googleapis.com/auth/gmail.send" in preview["diff"]["added_permissions"]

    with pytest.raises(ValueError, match="显式审阅确认"):
        await service.upgrade(
            workspace_id="workspace-a",
            installation_id=record.id,
            expected_current_version="0.9.0",
            target_version="1.0.0",
            expected_impact_hash="a" * 64,
            confirmed=False,
        )

    with pytest.raises(ValueError, match="受影响资源已变化"):
        await service.upgrade(
            workspace_id="workspace-a",
            installation_id=record.id,
            expected_current_version="0.9.0",
            target_version="1.0.0",
            expected_impact_hash="b" * 64,
            confirmed=True,
        )

    upgraded = await service.upgrade(
        workspace_id="workspace-a",
        installation_id=record.id,
        expected_current_version="0.9.0",
        target_version="1.0.0",
        expected_impact_hash="a" * 64,
        confirmed=True,
    )
    assert upgraded.version == "1.0.0"
    assert record.id in service._repo.locked_ids


@pytest.mark.asyncio
async def test_impact_counts_connections_enabled_actions_and_distinct_workflows() -> None:
    session = FakeSession(
        [
            FakeScalarResult(
                [
                    SimpleNamespace(
                        id="connection-1",
                        display_name="Work Gmail",
                        provider="gmail",
                        status="active",
                    )
                ]
            ),
            FakeScalarResult(
                [
                    SimpleNamespace(
                        id="binding-1",
                        action_id="gmail.search_messages",
                        enabled=True,
                        exposed=True,
                        approval_mode="not_required",
                    ),
                    SimpleNamespace(
                        id="binding-2",
                        action_id="gmail.send_message",
                        enabled=False,
                        exposed=True,
                        approval_mode="always",
                    ),
                ]
            ),
            FakeRowsResult(
                [
                    (
                        SimpleNamespace(
                            id="node-1",
                            title="Search inbox",
                            config={"tool": "gmail_search_messages_connection1"},
                        ),
                        SimpleNamespace(id="workflow-1", name="Inbox triage"),
                    ),
                    (
                        SimpleNamespace(
                            id="node-2",
                            title="Read message",
                            config={"toolName": "gmail_read_message_connection1"},
                        ),
                        SimpleNamespace(id="workflow-1", name="Inbox triage"),
                    ),
                ]
            ),
        ]
    )
    service = IntegrationInstallationService(session)
    service._repo = FakeInstallationRepository()
    record, _ = await service.install(workspace_id="workspace-a", plugin_id="gmail", installed_by="user-a")

    impact = await service.get_impact(workspace_id="workspace-a", installation_id=record.id)

    assert impact["connection_count"] == 1
    assert impact["enabled_action_count"] == 1
    assert impact["workflow_count"] == 1
    assert len(impact["resources"]) == 3
    assert len(impact["impact_hash"]) == 64


@pytest.mark.asyncio
async def test_rollback_preview_selects_nearest_older_signed_release_by_default() -> None:
    service = build_service()
    record, _ = await service.install(workspace_id="workspace-a", plugin_id="gmail", installed_by="user-a")

    async def fake_impact(**_kwargs):
        return {
            "installation_id": record.id,
            "plugin_id": "gmail",
            "connection_count": 0,
            "enabled_action_count": 0,
            "workflow_count": 0,
            "resources": [],
            "impact_hash": "c" * 64,
        }

    service.get_impact = fake_impact
    preview = await service.preview_rollback(
        workspace_id="workspace-a",
        installation_id=record.id,
    )

    assert preview["current_version"] == "1.0.0"
    assert preview["target_version"] == "0.9.0"
    assert preview["rollback_available"] is True
    assert preview["diff"]["removed_actions"] == ["gmail.create_draft", "gmail.send_message"]


@pytest.mark.asyncio
async def test_rollback_preview_rejects_plugin_without_an_older_archive() -> None:
    service = build_service()
    record, _ = await service.install(workspace_id="workspace-a", plugin_id="slack", installed_by="user-a")

    with pytest.raises(ValueError, match="not present in the immutable archive"):
        await service.preview_rollback(
            workspace_id="workspace-a",
            installation_id=record.id,
        )
