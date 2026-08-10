import json
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from app.config import settings
from app.services.integration_oauth_service import GOOGLE_CALENDAR_SCOPES, IntegrationOAuthService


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
        self.installation = SimpleNamespace(id="calendar-installation", enabled=True, version=version)

    async def get_by_plugin(self, workspace_id: str, plugin_id: str):
        if workspace_id == "workspace-a" and plugin_id == "google-calendar":
            return self.installation
        return None


class FakeProviderConfigRepository:
    def __init__(self):
        self.config = SimpleNamespace(
            enabled=True,
            authorization_mode="user_oauth",
            client_id="calendar-client-id",
            client_secret="calendar-client-secret",
        )

    async def get(self, workspace_id: str, provider: str):
        if workspace_id == "workspace-a" and provider == "google-calendar":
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
async def test_calendar_authorization_uses_pkce_scopes_and_provider_callback() -> None:
    service, repository = build_service()

    authorization_url = await service.start_google_calendar_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="研发日历",
    )

    query = parse_qs(urlparse(authorization_url).query)
    raw_state = query["state"][0]
    assert query["redirect_uri"] == ["http://localhost:18080/api/v1/integrations/oauth/google-calendar/callback"]
    assert query["scope"] == [" ".join(GOOGLE_CALENDAR_SCOPES)]
    assert query["code_challenge_method"] == ["S256"]
    assert query["access_type"] == ["offline"]
    assert service._state_hash(raw_state) in repository.states
    assert repository.states[service._state_hash(raw_state)].provider == "google-calendar"


@pytest.mark.asyncio
async def test_calendar_authorization_requires_upgrade_from_configuration_preview() -> None:
    service, _ = build_service(version="0.1.0")

    with pytest.raises(ValueError, match="升级到最新版本"):
        await service.start_google_calendar_authorization(
            workspace_id="workspace-a",
            user_id="user-a",
            display_name="研发日历",
        )


@pytest.mark.asyncio
async def test_calendar_callback_consumes_state_and_keeps_tokens_server_side() -> None:
    service, repository = build_service()
    authorization_url = await service.start_google_calendar_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="研发日历",
    )
    raw_state = parse_qs(urlparse(authorization_url).query)["state"][0]

    async def exchange(code: str, client_id: str, client_secret: str, code_verifier: str):
        assert code == "authorization-code"
        assert client_id == "calendar-client-id"
        assert client_secret == "calendar-client-secret"
        assert code_verifier
        return {
            "access_token": "sensitive-calendar-access-token",
            "refresh_token": "sensitive-calendar-refresh-token",
            "token_type": "Bearer",
            "scope": " ".join(GOOGLE_CALENDAR_SCOPES),
            "expires_in": 3600,
        }

    service._exchange_google_calendar_code = exchange
    connection = await service.complete_google_calendar_authorization(
        code="authorization-code",
        raw_state=raw_state,
    )

    assert connection.provider == "google-calendar"
    assert connection.owner_user_id == "user-a"
    assert connection.granted_scopes == list(GOOGLE_CALENDAR_SCOPES)
    assert connection.last_verified_at <= datetime.now(UTC)
    assert not hasattr(connection, "access_token")
    assert "sensitive-calendar-access-token" in repository.credentials[0].secret_payload
    with pytest.raises(ValueError, match="失效"):
        await service.complete_google_calendar_authorization(
            code="authorization-code",
            raw_state=raw_state,
        )


@pytest.mark.asyncio
async def test_calendar_refresh_preserves_refresh_token_and_scopes() -> None:
    service, repository = build_service()
    connection = SimpleNamespace(
        id="calendar-a",
        workspace_id="workspace-a",
        owner_user_id="user-a",
        provider="google-calendar",
        status="active",
        granted_scopes=list(GOOGLE_CALENDAR_SCOPES),
        expires_at=None,
        last_verified_at=None,
    )
    credential = SimpleNamespace(
        connection_id=connection.id,
        secret_payload=json.dumps({"access_token": "old-access", "refresh_token": "existing-calendar-refresh"}),
        refresh_after=None,
    )
    repository.connections.append(connection)
    repository.credentials.append(credential)

    async def refresh(refresh_token: str, client_id: str, client_secret: str):
        assert refresh_token == "existing-calendar-refresh"
        assert client_id == "calendar-client-id"
        assert client_secret == "calendar-client-secret"
        return {"access_token": "new-calendar-access", "expires_in": 3600}

    service._refresh_google_calendar_token = refresh
    refreshed = await service.refresh_google_calendar_connection(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id=connection.id,
    )

    payload = json.loads(credential.secret_payload)
    assert refreshed.status == "active"
    assert refreshed.granted_scopes == list(GOOGLE_CALENDAR_SCOPES)
    assert payload["access_token"] == "new-calendar-access"
    assert payload["refresh_token"] == "existing-calendar-refresh"


@pytest.mark.asyncio
async def test_calendar_disconnect_revokes_before_deleting_local_connection() -> None:
    service, repository = build_service()
    connection = SimpleNamespace(
        id="calendar-a",
        workspace_id="workspace-a",
        owner_user_id="user-a",
        provider="google-calendar",
    )
    repository.connections.append(connection)
    repository.credentials.append(
        SimpleNamespace(
            connection_id=connection.id,
            secret_payload=json.dumps({"refresh_token": "calendar-refresh-to-revoke"}),
        )
    )
    revoked: list[str] = []

    async def revoke(token: str):
        revoked.append(token)

    service._revoke_google_calendar_token = revoke
    ok = await service.disconnect_google_calendar_connection(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id=connection.id,
    )

    assert ok is True
    assert revoked == ["calendar-refresh-to-revoke"]
    assert repository.connections == []
    assert repository.credentials == []
