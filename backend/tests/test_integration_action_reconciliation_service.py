from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.api.v1.integrations import (
    list_outlook_action_executions,
    reconcile_outlook_action_execution,
)
from app.schemas.integration_action_execution import IntegrationActionExecutionReconcileRequest
from app.services.integration_action_reconciliation_service import (
    IN_PROGRESS_RECONCILIATION_DELAY,
    IntegrationActionReconciliationService,
)


class FakeScalarResult:
    def __init__(self, rows):
        self.rows = list(rows)

    def scalars(self):
        return self

    def all(self):
        return self.rows

    def scalar_one_or_none(self):
        return self.rows[0] if self.rows else None


class FakeSession:
    def __init__(self, rows):
        self.rows = rows
        self.flush_count = 0

    async def execute(self, _query):
        return FakeScalarResult(self.rows)

    async def flush(self):
        self.flush_count += 1


class FakeConnections:
    def __init__(self, provider="outlook"):
        self.provider = provider

    async def get_connection(self, workspace_id: str, connection_id: str):
        if workspace_id != "workspace-a" or connection_id != "connection-a":
            return None
        return SimpleNamespace(provider=self.provider)


def execution_row(*, status="uncertain", action_id="outlook.send_message", updated_at=None):
    timestamp = updated_at or datetime.now(UTC)
    return SimpleNamespace(
        id="execution-a",
        workspace_id="workspace-a",
        connection_id="connection-a",
        action_id=action_id,
        status=status,
        attempt_count=1,
        result_payload={},
        error_code="upstream_outcome_uncertain",
        created_at=timestamp,
        updated_at=timestamp,
    )


@pytest.mark.asyncio
async def test_list_open_serializes_no_mail_content_or_raw_idempotency_key() -> None:
    row = execution_row()
    session = FakeSession([row])
    service = IntegrationActionReconciliationService(session)
    service._connections = FakeConnections()

    records = await service.list_open(workspace_id="workspace-a", connection_id="connection-a")
    payload = service.serialize(records[0])

    assert payload["id"] == "execution-a"
    assert payload["canReconcile"] is True
    assert "resultPayload" not in payload
    assert "requestHash" not in payload
    assert "idempotencyKeyHash" not in payload


def test_in_progress_requires_staleness_but_uncertain_is_immediately_reconcilable() -> None:
    now = datetime.now(UTC)
    active = execution_row(status="in_progress", updated_at=now)
    stale = execution_row(
        status="in_progress",
        updated_at=now - IN_PROGRESS_RECONCILIATION_DELAY - timedelta(seconds=1),
    )

    assert not IntegrationActionReconciliationService.can_reconcile(active, now=now)
    assert IntegrationActionReconciliationService.can_reconcile(stale, now=now)
    assert IntegrationActionReconciliationService.can_reconcile(execution_row(status="uncertain"), now=now)


@pytest.mark.asyncio
async def test_confirmed_success_requires_matching_mailbox_evidence() -> None:
    row = execution_row(action_id="outlook.send_message")
    session = FakeSession([row])
    service = IntegrationActionReconciliationService(session)
    service._connections = FakeConnections()

    with pytest.raises(ValueError, match="matching mailbox evidence"):
        await service.reconcile(
            workspace_id="workspace-a",
            connection_id="connection-a",
            execution_id=row.id,
            resolution="confirmed_succeeded",
            verification="draft_found",
        )

    reconciled = await service.reconcile(
        workspace_id="workspace-a",
        connection_id="connection-a",
        execution_id=row.id,
        resolution="confirmed_succeeded",
        verification="sent_item_found",
    )

    assert reconciled.status == "succeeded"
    assert reconciled.result_payload == {
        "manuallyReconciled": True,
        "confirmedOutcome": "succeeded",
        "verification": "sent_item_found",
    }
    assert session.flush_count == 1


@pytest.mark.asyncio
async def test_confirmed_not_applied_reopens_same_idempotency_key_for_retry() -> None:
    row = execution_row(action_id="outlook.create_draft")
    session = FakeSession([row])
    service = IntegrationActionReconciliationService(session)
    service._connections = FakeConnections()

    reconciled = await service.reconcile(
        workspace_id="workspace-a",
        connection_id="connection-a",
        execution_id=row.id,
        resolution="confirmed_not_applied",
        verification="not_found",
    )

    assert reconciled.status == "failed"
    assert reconciled.result_payload == {}
    assert reconciled.error_code == "manually_confirmed_not_applied"


@pytest.mark.asyncio
async def test_non_outlook_connection_is_rejected() -> None:
    service = IntegrationActionReconciliationService(FakeSession([]))
    service._connections = FakeConnections(provider="gmail")

    with pytest.raises(ValueError, match="Outlook connection"):
        await service.list_open(workspace_id="workspace-a", connection_id="connection-a")


def test_reconciliation_schema_and_routes_are_strictly_governed() -> None:
    body = IntegrationActionExecutionReconcileRequest(
        resolution="confirmed_succeeded",
        verification="sent_item_found",
    )
    assert body.resolution == "confirmed_succeeded"

    list_source = __import__("inspect").getsource(list_outlook_action_executions)
    reconcile_source = __import__("inspect").getsource(reconcile_outlook_action_execution)
    assert 'require_workspace_capability("integration.manage")' in list_source
    assert 'require_workspace_capability("integration.manage")' in reconcile_source
    assert "require_csrf_token" in reconcile_source
