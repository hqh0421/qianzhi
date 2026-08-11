from types import SimpleNamespace

import pytest

from app.core.agent.tool_safety import requires_confirmation
from app.services.integration_action_binding_service import (
    OUTLOOK_CREATE_DRAFT_ACTION,
    OUTLOOK_READ_MESSAGE_ACTION,
    OUTLOOK_SEARCH_MESSAGES_ACTION,
    OUTLOOK_SEND_MESSAGE_ACTION,
    IntegrationActionBindingService,
)
from app.services.integration_oauth_service import OUTLOOK_REQUIRED_SCOPES


class FakeBindingRepository:
    def __init__(self):
        self.rows: dict[tuple[str, str], SimpleNamespace] = {}

    async def list_active_for_user(self, workspace_id: str, user_id: str):
        return [row for row in self.rows.values() if row.workspace_id == workspace_id and row.owner_user_id == user_id]

    async def list_for_user(self, workspace_id: str, user_id: str):
        return await self.list_active_for_user(workspace_id, user_id)

    async def upsert(self, payload: dict):
        row = SimpleNamespace(**payload)
        self.rows[(row.connection_id, row.action_id)] = row
        return row


class FakeConnectionRepository:
    def __init__(self):
        self.connection = SimpleNamespace(
            id="outlook-a",
            workspace_id="workspace-a",
            owner_user_id="user-a",
            provider="outlook",
            status="active",
            granted_scopes=list(OUTLOOK_REQUIRED_SCOPES),
        )

    async def get_connection_for_user(self, workspace_id: str, user_id: str, connection_id: str):
        connection = self.connection
        if (
            connection.workspace_id == workspace_id
            and connection.owner_user_id == user_id
            and connection.id == connection_id
        ):
            return connection
        return None


def build_service() -> IntegrationActionBindingService:
    service = IntegrationActionBindingService(None)
    service._repo = FakeBindingRepository()
    service._connections = FakeConnectionRepository()
    return service


@pytest.mark.asyncio
async def test_outlook_actions_register_with_read_and_write_approval_modes() -> None:
    service = build_service()
    action_ids = (
        OUTLOOK_SEARCH_MESSAGES_ACTION,
        OUTLOOK_READ_MESSAGE_ACTION,
        OUTLOOK_CREATE_DRAFT_ACTION,
        OUTLOOK_SEND_MESSAGE_ACTION,
    )

    bindings = [
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="outlook-a",
            action_id=action_id,
            enabled=True,
        )
        for action_id in action_ids
    ]
    tools = await service.build_agent_tools("workspace-a", "user-a")

    assert [binding.approval_mode for binding in bindings] == [
        "not_required",
        "not_required",
        "always",
        "always",
    ]
    assert {tool.params["integrationAction"] for tool in tools} == set(action_ids)
    assert all(tool.params["connectionId"] == "outlook-a" for tool in tools)


@pytest.mark.asyncio
async def test_outlook_write_actions_require_their_specific_scopes() -> None:
    service = build_service()
    service._connections.connection.granted_scopes = [OUTLOOK_REQUIRED_SCOPES[0]]

    for action_id in (OUTLOOK_CREATE_DRAFT_ACTION, OUTLOOK_SEND_MESSAGE_ACTION):
        with pytest.raises(ValueError, match="重新授权"):
            await service.set_action_enabled(
                workspace_id="workspace-a",
                user_id="user-a",
                connection_id="outlook-a",
                action_id=action_id,
                enabled=True,
            )


@pytest.mark.asyncio
async def test_outlook_connection_rejects_mismatched_trusted_actor() -> None:
    service = build_service()
    binding = await service.set_action_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="outlook-a",
        action_id=OUTLOOK_SEARCH_MESSAGES_ACTION,
        enabled=True,
    )
    tool = service._build_outlook_search_tool(binding)

    result = await tool.executor({"actor_user_id": "user-b"}, None)

    assert result.ok is False
    assert result.errors == ["missing or mismatched trusted actor context"]


def test_outlook_writes_always_require_confirmation_even_in_full_access_mode() -> None:
    assert requires_confirmation("outlook_create_draft_connection", {}, approval_mode="full_access")
    assert requires_confirmation("outlook_send_message_connection", {}, approval_mode="full_access")
    assert not requires_confirmation("outlook_search_messages_connection", {}, approval_mode="full_access")
