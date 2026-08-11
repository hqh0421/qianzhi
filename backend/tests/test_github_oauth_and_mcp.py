import json
from datetime import datetime
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

import app.services.github_mcp_connector_service as mcp_module
from app.config import settings
from app.core.agent.mcp_client import McpServerInfo, McpToolInfo, McpToolResult
from app.services.github_mcp_connector_service import (
    GITHUB_MCP_OUTPUT_LIMIT,
    GITHUB_REMOTE_MCP_ENDPOINT,
    GitHubMcpConnectorService,
)
from app.services.github_oauth_service import GITHUB_OAUTH_SCOPES, GitHubOAuthService
from app.services.integration_provider_config_service import STRUCTURED_CONFIG_MARKER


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
        self.credentials = [item for item in self.credentials if item.connection_id != connection_id]
        return len(self.connections) != before


class FakeInstallationRepository:
    def __init__(self, version="1.0.0"):
        self.row = SimpleNamespace(id="github-install", enabled=True, version=version)

    async def get_by_plugin(self, workspace_id, plugin_id):
        return self.row if workspace_id == "workspace-a" and plugin_id == "github" else None


class FakeProviderConfigRepository:
    def __init__(self):
        self.row = SimpleNamespace(
            enabled=True,
            authorization_mode="user_oauth",
            client_id=STRUCTURED_CONFIG_MARKER,
            client_secret=json.dumps({"clientId": "github-client", "clientSecret": "github-secret"}),
        )

    async def get(self, workspace_id, provider):
        return self.row if workspace_id == "workspace-a" and provider == "github" else None


def build_oauth(version="1.0.0"):
    service = GitHubOAuthService(None)
    repository = FakeOAuthRepository()
    service._repo = repository
    service._installations = FakeInstallationRepository(version)
    service._provider_configs = FakeProviderConfigRepository()
    return service, repository


@pytest.fixture(autouse=True)
def oauth_settings(monkeypatch):
    monkeypatch.setattr(settings, "api_encryption_key", "test-key")
    monkeypatch.setattr(settings, "integration_oauth_callback_base_url", "http://localhost:18080")


@pytest.mark.asyncio
async def test_github_oauth_start_uses_pkce_scopes_and_current_release():
    service, repository = build_oauth()
    url = await service.start_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="我的代码",
    )
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    raw_state = query["state"][0]

    assert parsed.netloc == "github.com"
    assert query["scope"] == [" ".join(GITHUB_OAUTH_SCOPES)]
    assert query["redirect_uri"] == ["http://localhost:18080/api/v1/integrations/oauth/github/callback"]
    assert query["code_challenge_method"] == ["S256"]
    assert repository.states[service._state_hash(raw_state)].provider == "github"

    old_service, _ = build_oauth("0.3.7")
    with pytest.raises(ValueError, match="升级到最新版本"):
        await old_service.start_authorization(
            workspace_id="workspace-a",
            user_id="user-a",
            display_name="旧版",
        )


@pytest.mark.asyncio
async def test_github_callback_keeps_token_server_side_and_consumes_state_once():
    service, repository = build_oauth()
    url = await service.start_authorization(
        workspace_id="workspace-a",
        user_id="user-a",
        display_name="我的代码",
    )
    raw_state = parse_qs(urlparse(url).query)["state"][0]

    async def exchange(code, client_id, client_secret, code_verifier):
        assert (code, client_id, client_secret) == ("code-a", "github-client", "github-secret")
        assert code_verifier
        return {
            "access_token": "sensitive-github-token",
            "token_type": "bearer",
            "scope": "repo,read:user",
        }

    service._exchange_code = exchange
    connection = await service.complete_authorization(code="code-a", raw_state=raw_state)

    assert connection.provider == "github"
    assert connection.granted_scopes == ["repo", "read:user"]
    assert not hasattr(connection, "access_token")
    assert "sensitive-github-token" in repository.credentials[0].secret_payload
    with pytest.raises(ValueError, match="失效"):
        await service.complete_authorization(code="code-a", raw_state=raw_state)


@pytest.mark.asyncio
async def test_github_disconnect_revokes_remote_token_then_deletes_local_connection():
    service, repository = build_oauth()
    connection = SimpleNamespace(
        id="github-a",
        workspace_id="workspace-a",
        owner_user_id="user-a",
        provider="github",
        status="active",
        granted_scopes=list(GITHUB_OAUTH_SCOPES),
        expires_at=None,
        last_verified_at=None,
    )
    repository.connections.append(connection)
    repository.credentials.append(
        SimpleNamespace(
            connection_id=connection.id,
            secret_payload=json.dumps({"access_token": "server-token"}),
            refresh_after=None,
        )
    )
    revoked = []

    async def revoke(token, client_id, client_secret):
        revoked.append((token, client_id, client_secret))

    service._revoke_token = revoke
    assert await service.disconnect_connection(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id=connection.id,
    )
    assert revoked == [("server-token", "github-client", "github-secret")]
    assert repository.connections == []


@pytest.mark.asyncio
async def test_github_mcp_uses_official_endpoint_allowlist_readonly_headers_and_truncates(monkeypatch):
    captured = {}

    class FakeOAuth:
        def __init__(self, _session):
            pass

        async def get_access_token(self, **_kwargs):
            return SimpleNamespace(id="github-a"), "server-only-token"

    class FakeClient:
        async def connect(self):
            captured["connected"] = True

        async def close(self):
            captured["closed"] = True

        async def initialize(self, **kwargs):
            captured["initialize"] = kwargs
            return McpServerInfo(
                name="github-mcp",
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
                for name in mcp_module.GITHUB_MCP_ALLOWED_TOOLS
            ]

        async def call_tool(self, name, arguments):
            captured["call"] = (name, arguments)
            return McpToolResult(
                ok=True,
                content=[{"type": "text", "text": "x" * (GITHUB_MCP_OUTPUT_LIMIT + 10)}],
            )

    def http(endpoint, headers, timeout_seconds):
        captured.update(endpoint=endpoint, headers=headers, timeout=timeout_seconds)
        return FakeClient()

    monkeypatch.setattr(mcp_module, "GitHubOAuthService", FakeOAuth)
    monkeypatch.setattr(mcp_module.McpClient, "http", http)

    result = await GitHubMcpConnectorService(None).search_repositories(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="github-a",
        query="qianzhi",
    )

    assert captured["endpoint"] == GITHUB_REMOTE_MCP_ENDPOINT
    assert captured["headers"]["Authorization"] == "Bearer server-only-token"
    assert captured["headers"]["X-MCP-Readonly"] == "true"
    assert "search_repositories" in captured["headers"]["X-MCP-Tools"]
    assert captured["call"][0] == "search_repositories"
    assert result["truncated"] is True
    assert len(result["output"]) == GITHUB_MCP_OUTPUT_LIMIT
    assert "server-only-token" not in str(result)


@pytest.mark.asyncio
async def test_github_mcp_validates_inputs_before_network():
    service = GitHubMcpConnectorService(None)
    with pytest.raises(ValueError, match="不能为空"):
        await service.search_repositories(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="github-a",
            query="",
        )
    with pytest.raises(ValueError, match="状态"):
        await service.list_issues(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="github-a",
            owner="openai",
            repo="codex",
            state="all",
        )
