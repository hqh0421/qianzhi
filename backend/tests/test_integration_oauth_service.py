import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from app.config import settings
from app.services.integration_oauth_service import GMAIL_SCOPES, IntegrationOAuthService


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

    async def list_connections_for_user(self, workspace_id: str, user_id: str):
        return [row for row in self.connections if row.workspace_id == workspace_id and row.owner_user_id == user_id]

    async def get_connection_for_user(self, workspace_id: str, user_id: str, connection_id: str):
        return next(
            (
                row
                for row in self.connections
                if row.id == connection_id and row.workspace_id == workspace_id and row.owner_user_id == user_id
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
    def __init__(self):
        self.installation = SimpleNamespace(id="gmail-installation", enabled=True)

    async def get_by_plugin(self, workspace_id: str, plugin_id: str):
        return self.installation if workspace_id == "workspace-a" and plugin_id == "gmail" else None


class FakeProviderConfigRepository:
    def __init__(self):
        self.config = SimpleNamespace(
            enabled=True,
            authorization_mode="user_oauth",
            client_id="gmail-client-id",
            client_secret="gmail-client-secret",
        )

    async def get(self, workspace_id: str, provider: str):
        return self.config if workspace_id == "workspace-a" and provider == "gmail" else None


def build_service() -> tuple[IntegrationOAuthService, FakeOAuthRepository]:
    service = IntegrationOAuthService(None)
    oauth_repo = FakeOAuthRepository()
    service._repo = oauth_repo
    service._installations = FakeInstallationRepository()
    service._provider_configs = FakeProviderConfigRepository()
    return service, oauth_repo


@pytest.fixture(autouse=True)
def configure_oauth_settings(monkeypatch):
    monkeypatch.setattr(settings, "api_encryption_key", "test-integration-encryption-key")
    monkeypatch.setattr(settings, "integration_oauth_callback_base_url", "http://localhost:18080")


@pytest.mark.asyncio
async def test_gmail_authorization_url_has_one_time_state_and_minimum_scope() -> None:
    service, repo = build_service()

    authorization_url = await service.start_gmail_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="我的工作邮箱",
    )

    parsed = urlparse(authorization_url)
    query = parse_qs(parsed.query)
    state = query["state"][0]
    assert parsed.netloc == "accounts.google.com"
    assert query["redirect_uri"] == ["http://localhost:18080/api/v1/integrations/oauth/gmail/callback"]
    assert query["scope"] == [" ".join(GMAIL_SCOPES)]
    assert query["code_challenge_method"] == ["S256"]
    assert query["access_type"] == ["offline"]
    assert state not in str(repo.states.values())
    assert service._state_hash(state) in repo.states


@pytest.mark.asyncio
async def test_gmail_callback_consumes_state_once_and_keeps_token_out_of_connection() -> None:
    service, repo = build_service()
    authorization_url = await service.start_gmail_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="财务邮箱",
    )
    state = parse_qs(urlparse(authorization_url).query)["state"][0]

    async def exchange(_code: str, _client_id: str, _client_secret: str, code_verifier: str):
        assert code_verifier
        return {
            "access_token": "sensitive-access-token",
            "refresh_token": "sensitive-refresh-token",
            "token_type": "Bearer",
            "scope": " ".join(GMAIL_SCOPES),
            "expires_in": 3600,
        }

    service._exchange_gmail_code = exchange
    connection = await service.complete_gmail_authorization(code="authorization-code", raw_state=state)

    assert connection.workspace_id == "workspace-a"
    assert connection.owner_user_id == "user-a"
    assert connection.display_name == "财务邮箱"
    assert connection.granted_scopes == list(GMAIL_SCOPES)
    assert connection.expires_at > datetime.now(UTC) + timedelta(minutes=50)
    assert not hasattr(connection, "access_token")
    assert len(repo.credentials) == 1
    assert "sensitive-access-token" in repo.credentials[0].secret_payload
    with pytest.raises(ValueError, match="失效"):
        await service.complete_gmail_authorization(code="authorization-code", raw_state=state)


@pytest.mark.asyncio
async def test_gmail_connections_are_personal_and_workspace_scoped() -> None:
    service, _ = build_service()
    service._repo.connections.append(
        SimpleNamespace(workspace_id="workspace-a", owner_user_id="user-a", provider="gmail")
    )
    service._repo.connections.append(
        SimpleNamespace(workspace_id="workspace-a", owner_user_id="user-b", provider="gmail")
    )

    records = await service.list_user_connections("workspace-a", "user-a")

    assert len(records) == 1
    assert records[0].owner_user_id == "user-a"


@pytest.mark.asyncio
async def test_refresh_replaces_access_token_but_preserves_existing_refresh_token() -> None:
    service, repo = build_service()
    connection = SimpleNamespace(
        id="connection-a",
        workspace_id="workspace-a",
        owner_user_id="user-a",
        provider="gmail",
        status="active",
        granted_scopes=list(GMAIL_SCOPES),
        expires_at=None,
        last_verified_at=None,
    )
    credential = SimpleNamespace(
        connection_id=connection.id,
        secret_payload=json.dumps({"access_token": "old-access", "refresh_token": "existing-refresh"}),
        refresh_after=None,
    )
    repo.connections.append(connection)
    repo.credentials.append(credential)

    async def refresh(refresh_token: str, _client_id: str, _client_secret: str):
        assert refresh_token == "existing-refresh"
        return {"access_token": "new-access", "expires_in": 3600}

    service._refresh_gmail_token = refresh
    refreshed = await service.refresh_gmail_connection(
        workspace_id="workspace-a", user_id="user-a", connection_id=connection.id
    )

    payload = json.loads(credential.secret_payload)
    assert refreshed.status == "active"
    assert payload["access_token"] == "new-access"
    assert payload["refresh_token"] == "existing-refresh"


@pytest.mark.asyncio
async def test_invalid_refresh_marks_connection_for_reauthorization() -> None:
    service, repo = build_service()
    connection = SimpleNamespace(
        id="connection-a",
        workspace_id="workspace-a",
        owner_user_id="user-a",
        provider="gmail",
        status="active",
        granted_scopes=list(GMAIL_SCOPES),
        expires_at=None,
        last_verified_at=None,
    )
    repo.connections.append(connection)
    repo.credentials.append(
        SimpleNamespace(
            connection_id=connection.id, secret_payload=json.dumps({"refresh_token": "expired"}), refresh_after=None
        )
    )

    async def refresh(*_args):
        return None

    service._refresh_gmail_token = refresh
    result = await service.refresh_gmail_connection(
        workspace_id="workspace-a", user_id="user-a", connection_id=connection.id
    )

    assert result.status == "reauth_required"


@pytest.mark.asyncio
async def test_disconnect_revokes_refresh_token_before_removing_local_records() -> None:
    service, repo = build_service()
    connection = SimpleNamespace(
        id="connection-a", workspace_id="workspace-a", owner_user_id="user-a", provider="gmail"
    )
    repo.connections.append(connection)
    repo.credentials.append(
        SimpleNamespace(connection_id=connection.id, secret_payload=json.dumps({"refresh_token": "refresh-to-revoke"}))
    )
    revoked: list[str] = []

    async def revoke(token: str):
        revoked.append(token)

    service._revoke_gmail_token = revoke
    ok = await service.disconnect_gmail_connection(
        workspace_id="workspace-a", user_id="user-a", connection_id=connection.id
    )

    assert ok is True
    assert revoked == ["refresh-to-revoke"]
    assert repo.connections == []
    assert repo.credentials == []
