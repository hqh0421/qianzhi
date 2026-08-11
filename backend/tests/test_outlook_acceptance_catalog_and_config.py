import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import app.services.integration_acceptance_service as acceptance_module
from app.config import settings
from app.services.integration_acceptance_service import IntegrationAcceptanceService
from app.services.integration_catalog_service import get_catalog_item, get_catalog_release, get_current_catalog_release
from app.services.integration_oauth_service import OUTLOOK_REQUIRED_SCOPES
from app.services.integration_provider_config_service import (
    STRUCTURED_CONFIG_MARKER,
    IntegrationProviderConfigService,
)


class FakeAcceptanceRepository:
    def __init__(self, connection):
        self.connection = connection

    async def get_connection_for_user(self, workspace_id, actor_user_id, connection_id):
        return self.connection if connection_id == self.connection.id else None


@pytest.mark.asyncio
async def test_outlook_acceptance_runs_only_readonly_inbox_probe(monkeypatch) -> None:
    connection = SimpleNamespace(
        id="outlook-connection",
        provider="outlook",
        status="active",
        granted_scopes=list(OUTLOOK_REQUIRED_SCOPES),
        last_verified_at=None,
    )
    service = IntegrationAcceptanceService(None)
    service._repo = FakeAcceptanceRepository(connection)
    calls: list[tuple[str, dict]] = []

    class FakeOAuthService:
        def __init__(self, _session):
            pass

        async def get_outlook_access_token(self, **_kwargs):
            return connection, "server-only-token"

    class FakeOutlookConnector:
        def __init__(self, _session):
            pass

        async def _request_json(self, _token: str, path: str, params: dict):
            calls.append((path, params))
            return {"id": "inbox", "displayName": "Inbox", "totalItemCount": 3}

        async def _send_json(self, *_args, **_kwargs):
            raise AssertionError("acceptance must never execute a write request")

    monkeypatch.setattr(acceptance_module, "IntegrationOAuthService", FakeOAuthService)
    monkeypatch.setattr(acceptance_module, "OutlookConnectorService", FakeOutlookConnector)

    result = await service.run(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id=connection.id,
    )

    assert result["status"] == "passed"
    assert calls == [("/me/mailFolders/inbox", {"$select": "id,displayName,totalItemCount,unreadItemCount"})]
    assert "server-only-token" not in str(result)
    assert connection.last_verified_at is not None


def test_outlook_1_0_release_requires_explicit_upgrade_from_configuration_preview() -> None:
    item = get_catalog_item("outlook")
    preview = get_catalog_release("outlook", "0.2.6")
    current = get_current_catalog_release("outlook")

    assert item is not None
    assert preview is not None
    assert current is not None
    assert item.version == "1.0.0"
    assert item.runtime_ready is True
    assert item.action_count == 4
    assert preview.actions == frozenset()
    assert current.actions == {
        "outlook.search_messages",
        "outlook.read_message",
        "outlook.create_draft",
        "outlook.send_message",
    }
    assert "https://graph.microsoft.com/Mail.Send" in current.permissions


class FakeProviderConfigRepository:
    def __init__(self):
        self.row = SimpleNamespace(
            id="config-a",
            workspace_id="workspace-a",
            provider="outlook",
            client_id=STRUCTURED_CONFIG_MARKER,
            client_secret=json.dumps(
                {
                    "tenantId": "organizations",
                    "clientId": "existing-client",
                    "clientSecret": "existing-secret",
                }
            ),
            authorization_mode="user_oauth",
            enabled=True,
        )

    async def get(self, workspace_id: str, provider: str):
        return self.row if workspace_id == "workspace-a" and provider == "outlook" else None

    async def upsert(self, payload: dict):
        for key, value in payload.items():
            setattr(self.row, key, value)
        return self.row


@pytest.mark.asyncio
async def test_outlook_runtime_upgrade_keeps_three_structured_credentials(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_encryption_key", "test-key")
    service = IntegrationProviderConfigService(None)
    service._repo = FakeProviderConfigRepository()

    saved = await service.save_configuration(
        workspace_id="workspace-a",
        provider="outlook",
        client_id="",
        client_secret=None,
        authorization_mode="user_oauth",
        enabled=True,
        credentials={"clientId": "updated-client"},
    )
    credentials = IntegrationProviderConfigService._load_credentials(saved, "outlook")

    assert saved.client_id == STRUCTURED_CONFIG_MARKER
    assert credentials == {
        "tenantId": "organizations",
        "clientId": "updated-client",
        "clientSecret": "existing-secret",
    }


def test_outlook_routes_and_callback_are_registered_in_integration_api() -> None:
    source = (
        Path(__file__).parents[1] / "app" / "api" / "v1" / "integrations.py"
    ).read_text(encoding="utf-8")

    assert '@router.post("/connections/outlook/authorize"' in source
    assert '@router.get("/connections/{connection_id}/outlook/messages"' in source
    assert '@oauth_callback_router.get("/oauth/outlook/callback"' in source
    assert "refresh_outlook_connection" in source
    assert "disconnect_outlook_connection" in source
