from types import SimpleNamespace

import httpx
import pytest

from app.services.google_calendar_connector_service import GoogleCalendarConnectorService
from app.services.integration_oauth_service import (
    GOOGLE_CALENDAR_EVENTS_SCOPE,
    GOOGLE_CALENDAR_READONLY_SCOPE,
)


class FakeOAuthService:
    def __init__(self):
        self.calls: list[dict] = []

    async def get_google_calendar_access_token(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(id=kwargs["connection_id"]), "calendar-access-token"


@pytest.mark.asyncio
async def test_list_events_uses_readonly_scope_and_shapes_safe_results() -> None:
    service = GoogleCalendarConnectorService(None)
    service._oauth = FakeOAuthService()
    requests: list[tuple[str, dict]] = []

    async def request(_token: str, path: str, params: dict):
        requests.append((path, params))
        return {
            "items": [
                {
                    "id": "event-a",
                    "summary": "项目例会",
                    "start": {"dateTime": "2026-08-10T10:00:00+08:00", "timeZone": "Asia/Shanghai"},
                    "end": {"dateTime": "2026-08-10T11:00:00+08:00", "timeZone": "Asia/Shanghai"},
                    "attendees": [{"email": "alice@example.com", "responseStatus": "accepted"}],
                }
            ],
            "nextPageToken": "next-a",
            "timeZone": "Asia/Shanghai",
        }

    service._request_json = request
    result = await service.list_events(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="calendar-a",
        time_min="2026-08-10T00:00:00+08:00",
        max_results=10,
    )

    assert service._oauth.calls[0]["required_scopes"] == (GOOGLE_CALENDAR_READONLY_SCOPE,)
    assert requests[0][0] == "/calendars/primary/events"
    assert requests[0][1]["singleEvents"] == "true"
    assert result["events"][0]["summary"] == "项目例会"
    assert result["events"][0]["attendees"] == [{"email": "alice@example.com", "responseStatus": "accepted"}]
    assert "calendar-access-token" not in str(result)


@pytest.mark.asyncio
async def test_create_event_requires_write_scope_and_uses_deterministic_id() -> None:
    service = GoogleCalendarConnectorService(None)
    service._oauth = FakeOAuthService()
    requests: list[tuple[str, str, dict]] = []

    async def send(method: str, _token: str, path: str, body: dict):
        requests.append((method, path, body))
        return {
            **body,
            "status": "confirmed",
            "htmlLink": "https://calendar.google.com/event?eid=safe",
        }

    service._send_json = send
    kwargs = {
        "workspace_id": "workspace-a",
        "user_id": "user-a",
        "connection_id": "calendar-a",
        "calendar_id": "primary",
        "summary": "客户会议",
        "start_date_time": "2026-08-11T14:00:00+08:00",
        "end_date_time": "2026-08-11T15:00:00+08:00",
        "time_zone": "Asia/Shanghai",
        "idempotency_key": "workflow-run-123",
        "attendees": ["Alice <ALICE@example.com>", "alice@example.com"],
    }
    first = await service.create_event(**kwargs)
    await service.create_event(**kwargs)

    assert service._oauth.calls[0]["required_scopes"] == (GOOGLE_CALENDAR_EVENTS_SCOPE,)
    assert requests[0][0:2] == ("POST", "/calendars/primary/events")
    assert requests[0][2]["id"] == requests[1][2]["id"]
    assert requests[0][2]["attendees"] == [{"email": "alice@example.com"}]
    assert first["summary"] == "客户会议"


@pytest.mark.asyncio
async def test_update_event_requires_a_change_and_complete_time_range() -> None:
    service = GoogleCalendarConnectorService(None)
    service._oauth = FakeOAuthService()

    with pytest.raises(ValueError, match="至少需要一个变更字段"):
        await service.update_event(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="calendar-a",
            calendar_id="primary",
            event_id="event-a",
        )

    with pytest.raises(ValueError, match="必须同时提供"):
        await service.update_event(
            workspace_id="workspace-a",
            user_id="user-a",
            connection_id="calendar-a",
            calendar_id="primary",
            event_id="event-a",
            start_date_time="2026-08-11T14:00:00+08:00",
        )


def test_calendar_api_disabled_error_has_actionable_remediation() -> None:
    request = httpx.Request("GET", "https://www.googleapis.com/calendar/v3/calendars/primary")
    response = httpx.Response(
        403,
        request=request,
        json={"error": {"details": [{"reason": "SERVICE_DISABLED"}]}},
    )

    error = GoogleCalendarConnectorService._calendar_api_error(
        httpx.HTTPStatusError("forbidden", request=request, response=response),
        operation="读取",
    )

    assert "未启用 Calendar API" in str(error)
