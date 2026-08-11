import json
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from app.config import settings
from app.services.integration_oauth_service import (
    OUTLOOK_OAUTH_SCOPES,
    OUTLOOK_REQUIRED_SCOPES,
    IntegrationOAuthService,
)
from app.services.integration_provider_config_service import STRUCTURED_CONFIG_MARKER


class FakeOAuthRepository:
    def __init__(self):
        self.states: dict[str, SimpleNamespace] = {}
        self.connections: list[SimpleNamespace] = []
        self.credentials: list[SimpleNamespace] = []

    async def create_state(self, payload: dict):
        row = SimpleNamespace(**payload)
        self.states[row.state_hash] = row
        return row

    async def consume_state(self, state_hash: str, now: datetime):
        row = self.states.get(state_hash)
        if row is None or row.used_at is not None or row.expires_at <= now:
            return None
        row.used_at = now
        return row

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
                if row.workspace_id == workspace_id and row.owner_user_id == user_id and row.id == connection_id
            ),
            None,
        )

    async def get_credential(self, connection_id: str):
        return next((row for row in self.credentials if row.connection_id == connection_id), None)

    async def update_credential(self, credential, payload: str, refresh_after):
        credential.secret_payload = payload
        credential.refresh_after = refresh_after

    async def delete_connection(self, connection_id: str):
        before = len(self.connections)
        self.connections = [row for row in self.connections if row.id != connection_id]
        self.credentials = [row for row in self.credentials if row.connection_id != connection_id]
        return len(self.connections) != before


class FakeInstallationRepository:
    def __init__(self, version: str = "1.0.0"):
        self.installation = SimpleNamespace(id="outlook-installation", enabled=True, version=version)

    async def get_by_plugin(self, workspace_id: str, plugin_id: str):
        if workspace_id == "workspace-a" and plugin_id == "outlook":
            return self.installation
        return None


class FakeProviderConfigRepository:
    def __init__(self):
        self.config = SimpleNamespace(
            enabled=True,
            authorization_mode="user_oauth",
            client_id=STRUCTURED_CONFIG_MARKER,
            client_secret=json.dumps(
                {
                    "tenantId": "organizations",
                    "clientId": "outlook-client-id",
                    "clientSecret": "outlook-client-secret",
                }
            ),
        )

    async def get(self, workspace_id: str, provider: str):
        if workspace_id == "workspace-a" and provider == "outlook":
            return self.config
        return None


def build_service(version: str = "1.0.0") -> tuple[IntegrationOAuthService, FakeOAuthRepository]:
    service = IntegrationOAuthService(None)
    repository = FakeOAuthRepository()
    service._repo = repository
    service._installations = FakeInstallationRepository(version)
    service._provider_configs = FakeProviderConfigRepository()
    return service, repository


@pytest.fixture(autouse=True)
def configure_oauth_settings(monkeypatch):
    monkeypatch.setattr(settings, "api_encryption_key", "test-integration-encryption-key")
    monkeypatch.setattr(settings, "integration_oauth_callback_base_url", "http://localhost:18080")


@pytest.mark.asyncio
async def test_outlook_authorization_uses_tenant_pkce_scopes_and_callback() -> None:
    service, repository = build_service()

    authorization_url = await service.start_outlook_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="工作邮箱",
    )

    parsed = urlparse(authorization_url)
    query = parse_qs(parsed.query)
    raw_state = query["state"][0]
    assert parsed.path == "/organizations/oauth2/v2.0/authorize"
    assert query["redirect_uri"] == ["http://localhost:18080/api/v1/integrations/oauth/outlook/callback"]
    assert query["scope"] == [" ".join(OUTLOOK_OAUTH_SCOPES)]
    assert query["code_challenge_method"] == ["S256"]
    assert repository.states[service._state_hash(raw_state)].provider == "outlook"


@pytest.mark.asyncio
async def test_outlook_authorization_requires_upgrade_from_configuration_preview() -> None:
    service, _ = build_service(version="0.2.6")

    with pytest.raises(ValueError, match="升级到最新版本"):
        await service.start_outlook_authorization(
            workspace_id="workspace-a",
            user_id="user-a",
            display_name="工作邮箱",
        )


@pytest.mark.asyncio
async def test_outlook_callback_consumes_state_and_keeps_tokens_server_side() -> None:
    service, repository = build_service()
    authorization_url = await service.start_outlook_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="工作邮箱",
    )
    raw_state = parse_qs(urlparse(authorization_url).query)["state"][0]

    async def exchange(code: str, tenant_id: str, client_id: str, client_secret: str, code_verifier: str):
        assert (code, tenant_id, client_id, client_secret) == (
            "authorization-code",
            "organizations",
            "outlook-client-id",
            "outlook-client-secret",
        )
        assert code_verifier
        return {
            "access_token": "sensitive-outlook-access-token",
            "refresh_token": "sensitive-outlook-refresh-token",
            "token_type": "Bearer",
            "scope": " ".join(OUTLOOK_REQUIRED_SCOPES),
            "expires_in": 3600,
        }

    service._exchange_outlook_code = exchange
    connection = await service.complete_outlook_authorization(
        code="authorization-code",
        raw_state=raw_state,
    )

    assert connection.provider == "outlook"
    assert connection.owner_user_id == "user-a"
    assert connection.granted_scopes == list(OUTLOOK_REQUIRED_SCOPES)
    assert connection.last_verified_at <= datetime.now(UTC)
    assert not hasattr(connection, "access_token")
    assert "sensitive-outlook-access-token" in repository.credentials[0].secret_payload
    with pytest.raises(ValueError, match="失效"):
        await service.complete_outlook_authorization(code="authorization-code", raw_state=raw_state)


@pytest.mark.asyncio
async def test_outlook_refresh_rotates_refresh_token_and_disconnects_locally() -> None:
    service, repository = build_service()
    connection = SimpleNamespace(
        id="outlook-a",
        workspace_id="workspace-a",
        owner_user_id="user-a",
        provider="outlook",
        status="active",
        granted_scopes=list(OUTLOOK_REQUIRED_SCOPES),
        expires_at=None,
        last_verified_at=None,
    )
    credential = SimpleNamespace(
        connection_id=connection.id,
        secret_payload=json.dumps({"access_token": "old", "refresh_token": "old-refresh"}),
        refresh_after=None,
    )
    repository.connections.append(connection)
    repository.credentials.append(credential)

    async def refresh(refresh_token: str, tenant_id: str, client_id: str, client_secret: str):
        assert (refresh_token, tenant_id, client_id, client_secret) == (
            "old-refresh",
            "organizations",
            "outlook-client-id",
            "outlook-client-secret",
        )
        return {
            "access_token": "new-access",
            "refresh_token": "new-refresh",
            "scope": " ".join(OUTLOOK_REQUIRED_SCOPES),
            "expires_in": 3600,
        }

    service._refresh_outlook_token = refresh
    refreshed = await service.refresh_outlook_connection(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id=connection.id,
    )
    payload = json.loads(credential.secret_payload)

    assert refreshed.status == "active"
    assert payload["access_token"] == "new-access"
    assert payload["refresh_token"] == "new-refresh"
    assert await service.disconnect_outlook_connection(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id=connection.id,
    )
    assert repository.connections == []
    assert repository.credentials == []
