from types import SimpleNamespace

import pytest

from app.services.integration_action_binding_service import (
    DINGTALK_CREATE_TODO_ACTION,
    FEISHU_SEND_MESSAGE_ACTION,
    GMAIL_CREATE_DRAFT_ACTION,
    GMAIL_READ_MESSAGE_ACTION,
    GMAIL_SEARCH_MESSAGES_ACTION,
    GMAIL_SEND_MESSAGE_ACTION,
    IntegrationActionBindingService,
)
from app.services.integration_oauth_service import GMAIL_COMPOSE_SCOPE, GMAIL_SEND_SCOPE


class FakeBindingRepository:
    def __init__(self):
        self.rows: dict[tuple[str, str], SimpleNamespace] = {}

    async def list_for_user(self, workspace_id: str, owner_user_id: str):
        return [
            row
            for row in self.rows.values()
            if row.workspace_id == workspace_id and row.owner_user_id in (None, owner_user_id)
        ]

    async def list_active_for_user(self, workspace_id: str, owner_user_id: str):
        # Connection status filtering is exercised by the SQL repository; this
        # in-memory fixture represents only active test connections.
        return await self.list_for_user(workspace_id, owner_user_id)

    async def get(self, connection_id: str, action_id: str):
        return self.rows.get((connection_id, action_id))

    async def upsert(self, payload: dict):
        key = (payload["connection_id"], payload["action_id"])
        row = self.rows.get(key)
        if row is None:
            row = SimpleNamespace(**payload)
            self.rows[key] = row
        else:
            row.enabled = payload["enabled"]
            row.exposed = payload["exposed"]
            row.approval_mode = payload["approval_mode"]
        return row


class FakeConnectionRepository:
    def __init__(self):
        self.connections = [
            SimpleNamespace(
                id="connection-a",
                workspace_id="workspace-a",
                owner_user_id="user-a",
                provider="gmail",
                status="active",
                granted_scopes=[GMAIL_COMPOSE_SCOPE, GMAIL_SEND_SCOPE],
            )
        ]

    async def get_connection_for_user(self, workspace_id: str, user_id: str, connection_id: str):
        return next(
            (
                row
                for row in self.connections
                if row.workspace_id == workspace_id and row.id == connection_id and row.owner_user_id in (None, user_id)
            ),
            None,
        )


def build_service() -> IntegrationActionBindingService:
    service = IntegrationActionBindingService(None)
    service._repo = FakeBindingRepository()
    service._connections = FakeConnectionRepository()
    return service


@pytest.mark.asyncio
async def test_action_binding_is_scoped_to_the_connection_owner() -> None:
    service = build_service()

    binding = await service.set_gmail_search_messages_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        enabled=True,
    )

    assert binding.action_id == GMAIL_SEARCH_MESSAGES_ACTION
    assert binding.enabled is True
    assert binding.exposed is True
    assert len(await service.build_agent_tools("workspace-a", "user-a")) == 1
    assert await service.build_agent_tools("workspace-a", "user-b") == []


@pytest.mark.asyncio
async def test_read_message_binding_registers_a_separate_owner_scoped_tool() -> None:
    service = build_service()

    binding = await service.set_gmail_read_message_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        enabled=True,
    )

    assert binding.action_id == GMAIL_READ_MESSAGE_ACTION
    tools = await service.build_agent_tools("workspace-a", "user-a")
    assert len(tools) == 1
    assert tools[0].name.startswith("gmail_read_message_")


@pytest.mark.asyncio
async def test_bound_gmail_read_tool_requires_matching_trusted_actor(monkeypatch) -> None:
    service = build_service()
    binding = await service.set_gmail_read_message_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        enabled=True,
    )
    tool = service._build_gmail_read_tool(binding)
    calls: list[dict] = []

    class FakeGmailConnector:
        def __init__(self, _session):
            pass

        async def get_message(self, **kwargs):
            calls.append(kwargs)
            return {"id": "message-a", "bodyText": "正文"}

    monkeypatch.setattr("app.services.integration_action_binding_service.GmailConnectorService", FakeGmailConnector)

    rejected = await tool.executor({"messageId": "message-a"}, None)
    accepted = await tool.executor({"actor_user_id": "user-a", "messageId": "message-a"}, None)

    assert rejected.ok is False
    assert accepted.ok is True
    assert calls == [
        {
            "workspace_id": "workspace-a",
            "user_id": "user-a",
            "connection_id": "connection-a",
            "message_id": "message-a",
        }
    ]


@pytest.mark.asyncio
async def test_bound_gmail_tool_requires_matching_trusted_actor(monkeypatch) -> None:
    service = build_service()
    binding = await service.set_gmail_search_messages_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        enabled=True,
    )
    tool = service._build_gmail_search_tool(binding)
    calls: list[dict] = []

    class FakeGmailConnector:
        def __init__(self, _session):
            pass

        async def list_messages(self, **kwargs):
            calls.append(kwargs)
            return {"messages": [{"id": "message-a"}], "nextPageToken": None, "resultSizeEstimate": 1}

    monkeypatch.setattr("app.services.integration_action_binding_service.GmailConnectorService", FakeGmailConnector)

    rejected = await tool.executor({"query": "is:unread"}, None)
    accepted = await tool.executor({"actor_user_id": "user-a", "query": "is:unread", "max_results": 3}, None)

    assert rejected.ok is False
    assert accepted.ok is True
    assert calls == [
        {
            "workspace_id": "workspace-a",
            "user_id": "user-a",
            "connection_id": "connection-a",
            "query": "is:unread",
            "max_results": 3,
            "page_token": "",
        }
    ]


@pytest.mark.asyncio
async def test_gmail_write_actions_require_scope_and_are_always_approved() -> None:
    service = build_service()
    connection = service._connections.connections[0]
    connection.granted_scopes = []

    with pytest.raises(ValueError, match="重新授权"):
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="connection-a",
            action_id=GMAIL_SEND_MESSAGE_ACTION,
            enabled=True,
        )

    connection.granted_scopes = [GMAIL_COMPOSE_SCOPE, GMAIL_SEND_SCOPE]
    draft = await service.set_action_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        action_id=GMAIL_CREATE_DRAFT_ACTION,
        enabled=True,
    )
    send = await service.set_action_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        action_id=GMAIL_SEND_MESSAGE_ACTION,
        enabled=True,
    )

    assert draft.approval_mode == "always"
    assert send.approval_mode == "always"
    assert {tool.name.split("_connection")[0] for tool in await service.build_agent_tools("workspace-a", "user-a")} == {
        "gmail_create_draft",
        "gmail_send_message",
    }


@pytest.mark.asyncio
async def test_workspace_actions_require_admin_to_configure_but_are_visible_to_members() -> None:
    service = build_service()
    service._connections.connections.append(
        SimpleNamespace(
            id="feishu-connection",
            workspace_id="workspace-a",
            owner_user_id=None,
            provider="feishu",
            status="active",
            granted_scopes=["workspace_app"],
        )
    )

    with pytest.raises(ValueError, match="integration.manage"):
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="feishu-connection",
            action_id=FEISHU_SEND_MESSAGE_ACTION,
            enabled=True,
        )

    binding = await service.set_action_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="feishu-connection",
        action_id=FEISHU_SEND_MESSAGE_ACTION,
        enabled=True,
        can_manage_workspace=True,
    )
    member_tools = await service.build_agent_tools("workspace-a", "user-b")

    assert binding.owner_user_id is None
    assert binding.approval_mode == "always"
    assert len(member_tools) == 1
    assert member_tools[0].name.startswith("feishu_send_message_")


@pytest.mark.asyncio
async def test_action_id_must_match_connection_provider() -> None:
    service = build_service()

    with pytest.raises(ValueError, match="动作不匹配"):
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="connection-a",
            action_id=DINGTALK_CREATE_TODO_ACTION,
            enabled=True,
            can_manage_workspace=True,
        )
