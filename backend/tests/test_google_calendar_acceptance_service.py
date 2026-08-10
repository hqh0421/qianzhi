from types import SimpleNamespace

import pytest

import app.services.integration_acceptance_service as acceptance_module
from app.services.integration_acceptance_service import IntegrationAcceptanceService
from app.services.integration_oauth_service import GOOGLE_CALENDAR_SCOPES


class FakeRepository:
    def __init__(self, connection):
        self.connection = connection

    async def get_connection_for_user(self, workspace_id, actor_user_id, connection_id):
        return self.connection if connection_id == self.connection.id else None


@pytest.mark.asyncio
async def test_calendar_acceptance_runs_only_readonly_primary_calendar_probe(monkeypatch) -> None:
    connection = SimpleNamespace(
        id="calendar-connection",
        provider="google-calendar",
        status="active",
        granted_scopes=list(GOOGLE_CALENDAR_SCOPES),
        last_verified_at=None,
    )
    service = IntegrationAcceptanceService(None)
    service._repo = FakeRepository(connection)
    calls: list[tuple[str, dict]] = []

    class FakeOAuthService:
        def __init__(self, _session):
            pass

        async def get_google_calendar_access_token(self, **_kwargs):
            return connection, "server-only-token"

    class FakeCalendarConnector:
        def __init__(self, _session):
            pass

        async def _request_json(self, _token: str, path: str, params: dict):
            calls.append((path, params))
            return {"id": "primary", "summary": "Main calendar"}

        async def _send_json(self, *_args, **_kwargs):
            raise AssertionError("acceptance must never execute a write request")

    monkeypatch.setattr(acceptance_module, "IntegrationOAuthService", FakeOAuthService)
    monkeypatch.setattr(acceptance_module, "GoogleCalendarConnectorService", FakeCalendarConnector)

    result = await service.run(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id=connection.id,
    )

    assert result["status"] == "passed"
    assert calls == [("/calendars/primary", {})]
    assert next(item for item in result["checks"] if item["id"] == "scope_coverage")["status"] == "passed"
    assert "server-only-token" not in str(result)
    assert connection.last_verified_at is not None


@pytest.mark.asyncio
async def test_calendar_acceptance_fails_before_probe_when_write_scope_is_missing(monkeypatch) -> None:
    connection = SimpleNamespace(
        id="calendar-connection",
        provider="google-calendar",
        status="active",
        granted_scopes=[GOOGLE_CALENDAR_SCOPES[0]],
        last_verified_at=None,
    )
    service = IntegrationAcceptanceService(None)
    service._repo = FakeRepository(connection)

    class FakeOAuthService:
        def __init__(self, _session):
            pass

        async def get_google_calendar_access_token(self, **_kwargs):
            return connection, "server-only-token"

    class FailingIfProbed:
        def __init__(self, _session):
            raise AssertionError("provider probe must not run with incomplete scopes")

    monkeypatch.setattr(acceptance_module, "IntegrationOAuthService", FakeOAuthService)
    monkeypatch.setattr(acceptance_module, "GoogleCalendarConnectorService", FailingIfProbed)

    result = await service.run(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id=connection.id,
    )

    assert result["status"] == "failed"
    assert next(item for item in result["checks"] if item["id"] == "scope_coverage")["status"] == "failed"
