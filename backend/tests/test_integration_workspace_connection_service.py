import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.config import settings
from app.services.integration_workspace_connection_service import IntegrationWorkspaceConnectionService


class FakeConnectionRepository:
    def __init__(self):
        self.connections: list[SimpleNamespace] = []
        self.credentials: list[SimpleNamespace] = []

    async def get_workspace_app_connection(self, workspace_id: str, provider: str):
        return next(
            (
                row
                for row in self.connections
                if row.workspace_id == workspace_id
                and row.provider == provider
                and row.auth_mode == "workspace_app"
                and row.owner_user_id is None
            ),
            None,
        )

    async def create_connection(self, payload: dict):
        row = SimpleNamespace(**payload)
        self.connections.append(row)
        return row

    async def create_credential(self, payload: dict):
        row = SimpleNamespace(**payload)
        self.credentials.append(row)
        return row

    async def get_connection_for_user(self, workspace_id: str, user_id: str, connection_id: str):
        return next(
            (
                row
                for row in self.connections
                if row.workspace_id == workspace_id and row.id == connection_id and row.owner_user_id in (None, user_id)
            ),
            None,
        )

    async def get_connection(self, workspace_id: str, connection_id: str):
        return next(
            (row for row in self.connections if row.workspace_id == workspace_id and row.id == connection_id),
            None,
        )

    async def get_credential(self, connection_id: str):
        return next((row for row in self.credentials if row.connection_id == connection_id), None)

    async def get_credential_for_update(self, connection_id: str):
        return await self.get_credential(connection_id)

    async def update_credential(self, credential, payload: str, refresh_after):
        credential.secret_payload = payload
        credential.refresh_after = refresh_after

    async def delete_connection(self, connection_id: str):
        before = len(self.connections)
        self.connections = [row for row in self.connections if row.id != connection_id]
        self.credentials = [row for row in self.credentials if row.connection_id != connection_id]
        return len(self.connections) != before


class FakeInstallationRepository:
    async def get_by_plugin(self, workspace_id: str, plugin_id: str):
        if workspace_id == "workspace-a" and plugin_id in {"feishu", "dingtalk"}:
            return SimpleNamespace(id=f"{plugin_id}-installation", enabled=True)
        return None


class FakeProviderConfigRepository:
    async def get(self, workspace_id: str, provider: str):
        if workspace_id == "workspace-a" and provider in {"feishu", "dingtalk"}:
            return SimpleNamespace(
                enabled=True,
                authorization_mode="workspace_app",
                client_id=f"{provider}-app-id",
                client_secret=f"{provider}-app-secret",
            )
        return None


def build_service() -> tuple[IntegrationWorkspaceConnectionService, FakeConnectionRepository]:
    service = IntegrationWorkspaceConnectionService(None)
    repository = FakeConnectionRepository()
    service._repo = repository
    service._installations = FakeInstallationRepository()
    service._provider_configs = FakeProviderConfigRepository()
    return service, repository


@pytest.fixture(autouse=True)
def configure_encryption_key(monkeypatch):
    monkeypatch.setattr(settings, "api_encryption_key", "test-integration-encryption-key")


@pytest.mark.asyncio
async def test_connect_creates_one_workspace_owned_connection_and_keeps_token_separate() -> None:
    service, repository = build_service()
    expires_at = datetime.now(UTC) + timedelta(hours=2)
    calls: list[tuple[str, str, str]] = []

    async def fetch_token(provider: str, client_id: str, client_secret: str):
        calls.append((provider, client_id, client_secret))
        return {"access_token": "server-only-token", "expires_at": expires_at.isoformat()}, expires_at

    service._fetch_token = fetch_token
    connection = await service.connect(
        workspace_id="workspace-a",
        provider="feishu",
        display_name="运营飞书",
    )

    assert calls == [("feishu", "feishu-app-id", "feishu-app-secret")]
    assert connection.owner_user_id is None
    assert connection.auth_mode == "workspace_app"
    assert connection.display_name == "运营飞书"
    assert connection.granted_scopes == ["workspace_app"]
    assert not hasattr(connection, "access_token")
    assert len(repository.credentials) == 1
    assert json.loads(repository.credentials[0].secret_payload)["access_token"] == "server-only-token"


@pytest.mark.asyncio
async def test_reconnect_updates_existing_connection_instead_of_creating_a_duplicate() -> None:
    service, repository = build_service()
    sequence = iter(("token-one", "token-two"))

    async def fetch_token(_provider: str, _client_id: str, _client_secret: str):
        expires_at = datetime.now(UTC) + timedelta(hours=2)
        token = next(sequence)
        return {"access_token": token, "expires_at": expires_at.isoformat()}, expires_at

    service._fetch_token = fetch_token
    first = await service.connect(workspace_id="workspace-a", provider="dingtalk", display_name="")
    second = await service.connect(
        workspace_id="workspace-a",
        provider="dingtalk",
        display_name="销售钉钉",
    )

    assert second.id == first.id
    assert second.display_name == "销售钉钉"
    assert len(repository.connections) == 1
    assert len(repository.credentials) == 1
    assert json.loads(repository.credentials[0].secret_payload)["access_token"] == "token-two"


@pytest.mark.asyncio
async def test_shared_connection_refreshes_expiring_token_for_any_workspace_actor() -> None:
    service, repository = build_service()
    expired_at = datetime.now(UTC) + timedelta(seconds=30)
    connection = SimpleNamespace(
        id="feishu-connection",
        workspace_id="workspace-a",
        installation_id="feishu-installation",
        owner_user_id=None,
        provider="feishu",
        auth_mode="workspace_app",
        display_name="运营飞书",
        status="active",
        granted_scopes=["workspace_app"],
        expires_at=expired_at,
        last_verified_at=None,
    )
    repository.connections.append(connection)
    repository.credentials.append(
        SimpleNamespace(
            connection_id=connection.id,
            secret_payload=json.dumps({"access_token": "expiring-token", "expires_at": expired_at.isoformat()}),
            refresh_after=expired_at,
        )
    )

    async def fetch_token(_provider: str, _client_id: str, _client_secret: str):
        expires_at = datetime.now(UTC) + timedelta(hours=2)
        return {"access_token": "fresh-token", "expires_at": expires_at.isoformat()}, expires_at

    service._fetch_token = fetch_token
    resolved, access_token = await service.get_access_token(
        workspace_id="workspace-a",
        actor_user_id="workspace-member",
        connection_id=connection.id,
        provider="feishu",
    )

    assert resolved is connection
    assert access_token == "fresh-token"
    assert json.loads(repository.credentials[0].secret_payload)["access_token"] == "fresh-token"


@pytest.mark.asyncio
async def test_workspace_token_lease_rejects_personal_or_cross_workspace_connections() -> None:
    service, repository = build_service()
    expires_at = datetime.now(UTC) + timedelta(hours=2)
    repository.connections.extend(
        [
            SimpleNamespace(
                id="personal",
                workspace_id="workspace-a",
                owner_user_id="user-a",
                provider="feishu",
                auth_mode="workspace_app",
                status="active",
            ),
            SimpleNamespace(
                id="other-workspace",
                workspace_id="workspace-b",
                owner_user_id=None,
                provider="feishu",
                auth_mode="workspace_app",
                status="active",
            ),
        ]
    )
    repository.credentials.append(
        SimpleNamespace(
            connection_id="personal",
            secret_payload=json.dumps({"access_token": "must-not-leak", "expires_at": expires_at.isoformat()}),
        )
    )

    for connection_id in ("personal", "other-workspace"):
        with pytest.raises(ValueError, match="不存在或无权访问"):
            await service.get_access_token(
                workspace_id="workspace-a",
                actor_user_id="user-b",
                connection_id=connection_id,
                provider="feishu",
            )
