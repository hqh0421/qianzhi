from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.api.v1.integrations import _serialize_action_binding, _serialize_connection, _serialize_installation


class RefreshTrackingSession:
    def __init__(self) -> None:
        self.refreshed: list[object] = []

    async def refresh(self, instance: object) -> None:
        self.refreshed.append(instance)


@pytest.mark.asyncio
async def test_connection_response_refreshes_server_managed_timestamps() -> None:
    connection = SimpleNamespace(
        id="connection-a",
        provider="dingtalk",
        auth_mode="workspace_app",
        display_name="钉钉",
        status="active",
        granted_scopes=["workspace_app"],
        expires_at=None,
        last_verified_at=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    session = RefreshTrackingSession()

    response = await _serialize_connection(session, connection)

    assert session.refreshed == [connection]
    assert response.id == "connection-a"
    assert response.updated_at == connection.updated_at


@pytest.mark.asyncio
async def test_action_binding_response_refreshes_server_managed_timestamps() -> None:
    binding = SimpleNamespace(
        id="binding-a",
        connection_id="connection-a",
        action_id="dingtalk.create_todo",
        enabled=True,
        exposed=True,
        approval_mode="always",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    session = RefreshTrackingSession()

    response = await _serialize_action_binding(session, binding)

    assert session.refreshed == [binding]
    assert response.id == "binding-a"
    assert response.updated_at == binding.updated_at


@pytest.mark.asyncio
async def test_installation_response_refreshes_server_managed_timestamps() -> None:
    installation = SimpleNamespace(
        id="installation-a",
        workspace_id="workspace-a",
        plugin_id="dingtalk",
        version="1.0.0",
        status="configuration_required",
        enabled=True,
        installed_by=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    session = RefreshTrackingSession()

    response = await _serialize_installation(session, installation)

    assert session.refreshed == [installation]
    assert response.id == "installation-a"
    assert response.updated_at == installation.updated_at
    assert response.release_signature_status == "verified"
    assert response.release_manifest_sha256 is not None
    assert response.rollback_available is True
    assert response.rollback_target_version == "0.9.0"
