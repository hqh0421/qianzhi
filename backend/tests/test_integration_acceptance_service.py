from types import SimpleNamespace

import pytest

import app.services.integration_acceptance_service as acceptance_module
from app.services.integration_acceptance_service import IntegrationAcceptanceService


class FakeRepository:
    def __init__(self, connection):
        self.connection = connection

    async def get_connection_for_user(self, workspace_id, actor_user_id, connection_id):
        return self.connection if connection_id == self.connection.id else None


@pytest.mark.asyncio
async def test_workspace_acceptance_only_checks_token(monkeypatch):
    connection = SimpleNamespace(id="feishu-connection", provider="feishu", status="active", last_verified_at=None)
    service = IntegrationAcceptanceService(None)
    service._repo = FakeRepository(connection)

    class FakeWorkspaceConnection:
        def __init__(self, session):
            pass

        async def get_access_token(self, **kwargs):
            return connection, "tenant-token"

    monkeypatch.setattr(acceptance_module, "IntegrationWorkspaceConnectionService", FakeWorkspaceConnection)

    result = await service.run(workspace_id="workspace", actor_user_id="user", connection_id=connection.id)

    assert result["status"] == "passed"
    assert {item["id"] for item in result["checks"]} >= {"credential_available", "write_operations_not_executed"}
    assert all("token" not in item["message"] for item in result["checks"])


@pytest.mark.asyncio
async def test_workspace_acceptance_reports_token_failure_without_writes(monkeypatch):
    connection = SimpleNamespace(id="dingtalk-connection", provider="dingtalk", status="active", last_verified_at=None)
    service = IntegrationAcceptanceService(None)
    service._repo = FakeRepository(connection)

    class FailingWorkspaceConnection:
        def __init__(self, session):
            pass

        async def get_access_token(self, **kwargs):
            raise ValueError("钉钉应用凭据验证失败")

    monkeypatch.setattr(acceptance_module, "IntegrationWorkspaceConnectionService", FailingWorkspaceConnection)

    result = await service.run(workspace_id="workspace", actor_user_id="user", connection_id=connection.id)

    assert result["status"] == "failed"
    assert next(item for item in result["checks"] if item["id"] == "provider_probe")["status"] == "failed"
    assert (
        next(item for item in result["checks"] if item["id"] == "write_operations_not_executed")["status"]
        == "passed"
    )
