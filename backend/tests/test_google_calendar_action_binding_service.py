from datetime import datetime
from types import SimpleNamespace

import pytest

import app.services.integration_action_binding_service as action_module
from app.core.agent.tool_safety import requires_confirmation
from app.services.integration_action_binding_service import (
    GOOGLE_CALENDAR_CREATE_EVENT_ACTION,
    GOOGLE_CALENDAR_FIND_FREE_TIME_ACTION,
    GOOGLE_CALENDAR_LIST_EVENTS_ACTION,
    GOOGLE_CALENDAR_UPDATE_EVENT_ACTION,
    IntegrationActionBindingService,
)
from app.services.integration_oauth_service import GOOGLE_CALENDAR_SCOPES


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
            id="calendar-a",
            workspace_id="workspace-a",
            owner_user_id="user-a",
            provider="google-calendar",
            status="active",
            granted_scopes=list(GOOGLE_CALENDAR_SCOPES),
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
async def test_calendar_actions_register_with_read_and_write_approval_modes() -> None:
    service = build_service()
    action_ids = (
        GOOGLE_CALENDAR_LIST_EVENTS_ACTION,
        GOOGLE_CALENDAR_FIND_FREE_TIME_ACTION,
        GOOGLE_CALENDAR_CREATE_EVENT_ACTION,
        GOOGLE_CALENDAR_UPDATE_EVENT_ACTION,
    )

    bindings = [
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="calendar-a",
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
    assert all(tool.params["connectionId"] == "calendar-a" for tool in tools)


@pytest.mark.asyncio
async def test_calendar_write_action_requires_write_scope() -> None:
    service = build_service()
    service._connections.connection.granted_scopes = [GOOGLE_CALENDAR_SCOPES[0]]

    with pytest.raises(ValueError, match="重新授权"):
        await service.set_action_enabled(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="calendar-a",
            action_id=GOOGLE_CALENDAR_CREATE_EVENT_ACTION,
            enabled=True,
        )


@pytest.mark.asyncio
async def test_calendar_create_tool_passes_trusted_actor_and_iso_times(monkeypatch) -> None:
    service = build_service()
    binding = await service.set_action_enabled(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="calendar-a",
        action_id=GOOGLE_CALENDAR_CREATE_EVENT_ACTION,
        enabled=True,
    )
    calls: list[dict] = []

    class FakeConnector:
        def __init__(self, _session):
            pass

        async def create_event(self, **kwargs):
            calls.append(kwargs)
            return {"id": "event-a"}

    monkeypatch.setattr(action_module, "GoogleCalendarConnectorService", FakeConnector)
    tool = service._build_google_calendar_create_tool(binding)
    rejected = await tool.executor({}, None)
    accepted = await tool.executor(
        {
            "actor_user_id": "user-a",
            "calendar_id": "primary",
            "summary": "项目例会",
            "start_at": datetime.fromisoformat("2026-08-10T10:00:00+08:00"),
            "end_at": datetime.fromisoformat("2026-08-10T11:00:00+08:00"),
            "time_zone": "Asia/Shanghai",
            "description": "",
            "attendees": ["alice@example.com"],
            "idempotency_key": "workflow-run-123",
        },
        None,
    )

    assert rejected.ok is False
    assert accepted.ok is True
    assert calls[0]["user_id"] == "user-a"
    assert calls[0]["start_date_time"] == "2026-08-10T10:00:00+08:00"


def test_calendar_writes_always_require_confirmation_even_in_full_access_mode() -> None:
    assert requires_confirmation("google_calendar_create_event_connection", {}, approval_mode="full_access")
    assert requires_confirmation("google_calendar_update_event_connection", {}, approval_mode="full_access")
    assert not requires_confirmation("google_calendar_list_events_connection", {}, approval_mode="full_access")
