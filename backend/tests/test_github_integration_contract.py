from pathlib import Path
from types import SimpleNamespace

import pytest

import app.services.integration_acceptance_service as acceptance_module
from app.services.github_oauth_service import GITHUB_OAUTH_SCOPES
from app.services.integration_acceptance_service import IntegrationAcceptanceService
from app.services.integration_action_binding_service import (
    GITHUB_GET_FILE_CONTENTS_ACTION,
    GITHUB_GET_ME_ACTION,
    GITHUB_LIST_ISSUES_ACTION,
    GITHUB_SEARCH_REPOSITORIES_ACTION,
    IntegrationActionBindingService,
)
from app.services.integration_catalog_service import (
    get_catalog_item,
    get_catalog_release,
    get_current_catalog_release,
)


class FakeBindingRepository:
    def __init__(self):
        self.rows = {}

    async def list_active_for_user(self, workspace_id, user_id):
        return [row for row in self.rows.values() if row.workspace_id == workspace_id and row.owner_user_id == user_id]

    async def list_for_user(self, workspace_id, user_id):
        return await self.list_active_for_user(workspace_id, user_id)

    async def upsert(self, payload):
        row = SimpleNamespace(**payload)
        self.rows[(row.connection_id, row.action_id)] = row
        return row


class FakeConnectionRepository:
    def __init__(self):
        self.connection = SimpleNamespace(
            id="github-a",
            workspace_id="workspace-a",
            owner_user_id="user-a",
            provider="github",
            status="active",
            granted_scopes=list(GITHUB_OAUTH_SCOPES),
        )

    async def get_connection_for_user(self, workspace_id, user_id, connection_id):
        row = self.connection
        if row.workspace_id == workspace_id and row.owner_user_id == user_id and row.id == connection_id:
            return row
        return None


def build_binding_service():
    service = IntegrationActionBindingService(None)
    service._repo = FakeBindingRepository()
    service._connections = FakeConnectionRepository()
    return service


@pytest.mark.asyncio
async def test_github_actions_are_all_readonly_and_require_explicit_binding():
    service = build_binding_service()
    actions = (
        GITHUB_GET_ME_ACTION,
        GITHUB_SEARCH_REPOSITORIES_ACTION,
        GITHUB_GET_FILE_CONTENTS_ACTION,
        GITHUB_LIST_ISSUES_ACTION,
    )
    bindings = [
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="github-a",
            action_id=action,
            enabled=True,
        )
        for action in actions
    ]
    tools = await service.build_agent_tools("workspace-a", "user-a")

    assert all(binding.approval_mode == "not_required" for binding in bindings)
    assert {tool.params["integrationAction"] for tool in tools} == set(actions)
    assert all(tool.params["readOnly"] is True for tool in tools)


@pytest.mark.asyncio
async def test_github_actions_enforce_scope_and_trusted_actor():
    service = build_binding_service()
    service._connections.connection.granted_scopes = ["read:user"]
    with pytest.raises(ValueError, match="重新授权"):
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="github-a",
            action_id=GITHUB_SEARCH_REPOSITORIES_ACTION,
            enabled=True,
        )

    binding = await service.set_action_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="github-a",
        action_id=GITHUB_GET_ME_ACTION,
        enabled=True,
    )
    tool = service._build_github_get_me_tool(binding)
    result = await tool.executor({"actor_user_id": "user-b"}, None)
    assert result.ok is False
    assert result.errors == ["missing or mismatched trusted actor context"]


class FakeAcceptanceRepository:
    def __init__(self, connection):
        self.connection = connection

    async def get_connection_for_user(self, _workspace_id, _actor_user_id, connection_id):
        return self.connection if connection_id == self.connection.id else None


@pytest.mark.asyncio
async def test_github_acceptance_calls_only_get_me_probe(monkeypatch):
    connection = SimpleNamespace(
        id="github-a",
        provider="github",
        status="active",
        granted_scopes=list(GITHUB_OAUTH_SCOPES),
        last_verified_at=None,
    )
    service = IntegrationAcceptanceService(None)
    service._repo = FakeAcceptanceRepository(connection)
    calls = []

    class FakeOAuth:
        def __init__(self, _session):
            pass

        async def get_access_token(self, **kwargs):
            calls.append(("token", kwargs))
            return connection, "server-only-token"

    class FakeMcp:
        def __init__(self, _session):
            pass

        async def get_me(self, **kwargs):
            calls.append(("get_me", kwargs))
            return {"toolName": "get_me", "output": "octocat", "truncated": False}

    monkeypatch.setattr(acceptance_module, "GitHubOAuthService", FakeOAuth)
    monkeypatch.setattr(acceptance_module, "GitHubMcpConnectorService", FakeMcp)

    result = await service.run(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="github-a",
    )

    assert result["status"] == "passed"
    assert [item[0] for item in calls] == ["token", "get_me"]
    assert "server-only-token" not in str(result)
    assert connection.last_verified_at is not None


def test_github_release_and_routes_expose_oauth_mcp_upgrade():
    item = get_catalog_item("github")
    preview = get_catalog_release("github", "0.3.7")
    current = get_current_catalog_release("github")

    assert item is not None and item.version == "1.0.0"
    assert item.runtime_ready is True
    assert item.component_types == ["mcp"]
    assert preview is not None and preview.actions == frozenset()
    assert current is not None
    assert current.actions == {
        "github.get_me",
        "github.search_repositories",
        "github.get_file_contents",
        "github.list_issues",
    }
    assert current.permissions == {"repo", "read:user"}

    source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "integrations.py").read_text(encoding="utf-8")
    assert '@router.post("/connections/github/authorize"' in source
    assert '@oauth_callback_router.get("/oauth/github/callback"' in source
    assert "GitHubOAuthService(session).refresh_connection" in source
    assert "GitHubOAuthService(session).disconnect_connection" in source


@pytest.mark.asyncio
async def test_github_full_acceptance_executes_all_four_action_bindings_without_retaining_output(monkeypatch):
    from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
    from app.services.integration_action_binding_service import (
        GitHubGetFileContentsInput,
        GitHubGetMeInput,
        GitHubListIssuesInput,
        GitHubSearchRepositoriesInput,
    )

    connection = SimpleNamespace(
        id="github-a",
        provider="github",
        status="active",
        granted_scopes=list(GITHUB_OAUTH_SCOPES),
        last_verified_at=None,
    )
    service = IntegrationAcceptanceService(None)
    service._repo = FakeAcceptanceRepository(connection)
    enabled = []
    executed = []

    class FakeOAuth:
        def __init__(self, _session):
            pass

        async def get_access_token(self, **_kwargs):
            return connection, "server-only-token"

    class FakeBindingService:
        def __init__(self, _session):
            pass

        async def set_action_enabled(self, **kwargs):
            enabled.append(kwargs["action_id"])

        async def build_agent_tools(self, _workspace_id, _user_id):
            models = {
                GITHUB_GET_ME_ACTION: GitHubGetMeInput,
                GITHUB_SEARCH_REPOSITORIES_ACTION: GitHubSearchRepositoriesInput,
                GITHUB_GET_FILE_CONTENTS_ACTION: GitHubGetFileContentsInput,
                GITHUB_LIST_ISSUES_ACTION: GitHubListIssuesInput,
            }
            definitions = []
            for action_id, model in models.items():

                async def executor(_payload, _session, action=action_id):
                    executed.append(action)
                    return AgentToolExecutionResult(
                        ok=True,
                        summary="provider output is intentionally not retained",
                        data={"sensitive": "must-not-enter-report"},
                    )

                definitions.append(
                    AgentToolDefinition(
                        name=action_id.replace(".", "_"),
                        title=action_id,
                        description="",
                        category="integration",
                        service="github",
                        input_model=model,
                        executor=executor,
                        params={"integrationAction": action_id, "connectionId": "github-a"},
                    )
                )
            return definitions

    monkeypatch.setattr(acceptance_module, "GitHubOAuthService", FakeOAuth)
    monkeypatch.setattr(acceptance_module, "IntegrationActionBindingService", FakeBindingService)
    result = await service.run(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="github-a",
        probe_config={
            "repository_owner": "test-owner",
            "repository_name": "test-repo",
            "repository_search_query": "repo:test-owner/test-repo",
            "test_file_path": "README.md",
            "ensure_action_bindings": True,
        },
    )
    expected = {
        GITHUB_GET_ME_ACTION,
        GITHUB_SEARCH_REPOSITORIES_ACTION,
        GITHUB_GET_FILE_CONTENTS_ACTION,
        GITHUB_LIST_ISSUES_ACTION,
    }
    assert set(enabled) == expected
    assert set(executed) == expected
    assert result["status"] == "passed"
    assert "must-not-enter-report" not in str(result)
    assert "test-owner" not in str(result)
