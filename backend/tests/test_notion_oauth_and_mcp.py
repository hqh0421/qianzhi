import json
from datetime import datetime
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

import app.services.notion_mcp_connector_service as mcp_module
from app.config import settings
from app.core.agent.mcp_client import McpServerInfo, McpToolInfo, McpToolResult
from app.services.notion_mcp_connector_service import NotionMcpConnectorService
from app.services.notion_oauth_service import NOTION_MCP_ENDPOINT, NotionOAuthService


class FakeOAuthRepository:
    def __init__(self):
        self.states = {}
        self.connections = []
        self.credentials = []

    async def create_state(self, payload):
        row = SimpleNamespace(**payload)
        self.states[row.state_hash] = row
        return row

    async def consume_state(self, state_hash: str, now: datetime):
        row = self.states.get(state_hash)
        if row is None or row.used_at is not None or row.expires_at <= now:
            return None
        row.used_at = now
        return row

    async def create_connection(self, payload):
        row = SimpleNamespace(**payload)
        self.connections.append(row)
        return row

    async def create_credential(self, payload):
        row = SimpleNamespace(**payload)
        self.credentials.append(row)
        return row

    async def get_connection_for_user(self, workspace_id, user_id, connection_id):
        return next(
            (
                item
                for item in self.connections
                if item.workspace_id == workspace_id and item.owner_user_id == user_id and item.id == connection_id
            ),
            None,
        )

    async def get_credential(self, connection_id):
        return next((item for item in self.credentials if item.connection_id == connection_id), None)

    async def get_credential_for_update(self, connection_id):
        return await self.get_credential(connection_id)

    async def update_credential(self, credential, payload, refresh_after):
        credential.secret_payload = payload
        credential.refresh_after = refresh_after

    async def delete_connection(self, connection_id):
        before = len(self.connections)
        self.connections = [item for item in self.connections if item.id != connection_id]
        return len(self.connections) != before


class FakeInstallationRepository:
    async def get_by_plugin(self, workspace_id, plugin_id):
        if workspace_id == "workspace-a" and plugin_id == "notion":
            return SimpleNamespace(id="notion-install", enabled=True, version="1.0.0")
        return None


def build_service():
    service = NotionOAuthService(None)
    repository = FakeOAuthRepository()
    service._repo = repository
    service._installations = FakeInstallationRepository()
    return service, repository


@pytest.fixture(autouse=True)
def oauth_settings(monkeypatch):
    monkeypatch.setattr(settings, "api_encryption_key", "test-key")
    monkeypatch.setattr(settings, "integration_oauth_callback_base_url", "http://localhost:18080")


@pytest.mark.asyncio
async def test_notion_oauth_discovers_registers_and_persists_connection_token_server_side():
    service, repository = build_service()

    async def discover():
        return {
            "authorization_endpoint": "https://api.notion.com/oauth/authorize",
            "token_endpoint": "https://api.notion.com/oauth/token",
            "registration_endpoint": "https://api.notion.com/oauth/register",
            "revocation_endpoint": "https://api.notion.com/oauth/revoke",
            "code_challenge_methods_supported": ["S256"],
            "scopes_supported": ["user"],
        }

    async def register(_metadata):
        return {"client_id": "dynamic-client"}

    async def token(_metadata, data):
        assert data["resource"] == NOTION_MCP_ENDPOINT
        assert data["code_verifier"]
        return {
            "access_token": "sensitive-notion-token",
            "refresh_token": "sensitive-refresh-token",
            "token_type": "Bearer",
            "scope": "user",
            "expires_in": 3600,
            "workspace_id": "workspace-secret",
        }

    service._discover_oauth_metadata = discover
    service._register_client = register
    service._request_token = token
    authorization_url = await service.start_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="My Notion",
    )
    query = parse_qs(urlparse(authorization_url).query)
    assert query["resource"] == [NOTION_MCP_ENDPOINT]
    assert query["code_challenge_method"] == ["S256"]
    raw_state = query["state"][0]
    state = repository.states[service._state_hash(raw_state)]
    assert json.loads(state.oauth_metadata)["client_id"] == "dynamic-client"

    connection = await service.complete_authorization(code="code-a", raw_state=raw_state)
    assert connection.provider == "notion"
    assert not hasattr(connection, "access_token")
    assert "sensitive-notion-token" in repository.credentials[0].secret_payload
    with pytest.raises(ValueError, match="失效"):
        await service.complete_authorization(code="code-a", raw_state=raw_state)


@pytest.mark.asyncio
async def test_notion_mcp_enforces_managed_allowlist_and_compatibility(monkeypatch):
    captured = {}

    class FakeOAuth:
        def __init__(self, _session):
            pass

        async def get_access_token(self, **_kwargs):
            return SimpleNamespace(id="notion-a"), "server-only-token"

    class FakeClient:
        async def connect(self):
            captured["connected"] = True

        async def close(self):
            captured["closed"] = True

        async def initialize(self, **_kwargs):
            return McpServerInfo(
                name="notion-mcp",
                version="1.0.0",
                protocol_version="2025-11-25",
                server_info={},
                capabilities={},
            )

        async def list_tools(self):
            return [
                McpToolInfo(
                    name=name,
                    title=name,
                    description="",
                    input_schema={"type": "object", "properties": {}},
                    output_schema={},
                    annotations={},
                )
                for name in ("notion-search", "notion-fetch", "notion-get-self", "notion-delete")
            ]

        async def call_tool(self, name, arguments):
            captured["call"] = (name, arguments)
            return McpToolResult(ok=True, content=[{"type": "text", "text": "redacted-result"}])

    def http(endpoint, headers, timeout_seconds):
        captured.update(endpoint=endpoint, headers=headers, timeout=timeout_seconds)
        return FakeClient()

    monkeypatch.setattr(mcp_module, "NotionOAuthService", FakeOAuth)
    monkeypatch.setattr(mcp_module.McpClient, "http", http)
    result = await NotionMcpConnectorService(None).search(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="notion-a",
        query="roadmap",
    )
    assert captured["endpoint"] == NOTION_MCP_ENDPOINT
    assert captured["headers"] == {"Authorization": "Bearer server-only-token"}
    assert captured["call"] == ("notion-search", {"query": "roadmap"})
    assert result["compatibility"]["resolvedTools"] == {
        "search": "notion-search",
        "fetch": "notion-fetch",
        "get_self": "notion-get-self",
    }
    assert "notion-delete" not in result["compatibility"]["resolvedTools"].values()
    assert "server-only-token" not in str(result)
