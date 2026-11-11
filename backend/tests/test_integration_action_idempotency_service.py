from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest

from app.services.integration_action_idempotency_service import (
    ExecutionReservation,
    IntegrationActionIdempotencyError,
    IntegrationActionIdempotencyService,
    _existing_decision,
)
from app.services.outlook_connector_service import OutlookGraphRequestError


class FakeExecutionStore:
    def __init__(self, reservation: ExecutionReservation):
        self.reservation = reservation
        self.reserve_calls: list[dict] = []
        self.finish_calls: list[tuple[str, dict]] = []

    async def reserve(self, **kwargs) -> ExecutionReservation:
        self.reserve_calls.append(kwargs)
        return self.reservation

    async def finish(self, execution_id: str, **kwargs) -> None:
        self.finish_calls.append((execution_id, kwargs))


def operation(result: dict | None = None, error: Exception | None = None) -> Callable[[], Awaitable[dict]]:
    async def run() -> dict:
        if error is not None:
            raise error
        return dict(result or {})

    return run


@pytest.mark.asyncio
async def test_success_is_persisted_and_replay_skips_remote_write() -> None:
    store = FakeExecutionStore(ExecutionReservation("execute", "execution-a", "in_progress", {}))
    service = IntegrationActionIdempotencyService(store)
    result = await service.execute(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="outlook-a",
        action_id="outlook.send_message",
        idempotency_key="run-12345678",
        request_payload={"to": ["test@example.com"], "subject": "测试"},
        operation=operation({"accepted": True}),
    )

    assert result == {"accepted": True, "idempotentReplay": False}
    assert store.finish_calls == [
        (
            "execution-a",
            {
                "status": "succeeded",
                "result": {"accepted": True, "idempotentReplay": False},
            },
        )
    ]

    replay_store = FakeExecutionStore(
        ExecutionReservation("replay", "execution-a", "succeeded", {"accepted": True})
    )
    called = False

    async def must_not_run() -> dict:
        nonlocal called
        called = True
        return {}

    replay = await IntegrationActionIdempotencyService(replay_store).execute(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="outlook-a",
        action_id="outlook.send_message",
        idempotency_key="run-12345678",
        request_payload={"to": ["test@example.com"], "subject": "测试"},
        operation=must_not_run,
    )

    assert replay == {"accepted": True, "idempotentReplay": True}
    assert called is False
    assert replay_store.finish_calls == []


@pytest.mark.asyncio
async def test_ambiguous_graph_failure_is_fail_closed() -> None:
    store = FakeExecutionStore(ExecutionReservation("execute", "execution-a", "in_progress", {}))
    service = IntegrationActionIdempotencyService(store)

    with pytest.raises(OutlookGraphRequestError, match="无法确认"):
        await service.execute(
            workspace_id="workspace-a",
            actor_user_id="user-a",
            connection_id="outlook-a",
            action_id="outlook.send_message",
            idempotency_key="run-12345678",
            request_payload={"subject": "测试"},
            operation=operation(
                error=OutlookGraphRequestError("无法确认写入结果", outcome_uncertain=True)
            ),
        )

    assert store.finish_calls == [
        (
            "execution-a",
            {"status": "uncertain", "error_code": "upstream_outcome_uncertain"},
        )
    ]

    blocked = IntegrationActionIdempotencyService(
        FakeExecutionStore(ExecutionReservation("blocked", "execution-a", "uncertain", {}))
    )
    with pytest.raises(IntegrationActionIdempotencyError, match="automatic retry is blocked"):
        await blocked.execute(
            workspace_id="workspace-a",
            actor_user_id="user-a",
            connection_id="outlook-a",
            action_id="outlook.send_message",
            idempotency_key="run-12345678",
            request_payload={"subject": "测试"},
            operation=operation({}),
        )


@pytest.mark.asyncio
async def test_definitive_rejection_can_retry_but_key_payload_conflict_is_rejected() -> None:
    store = FakeExecutionStore(ExecutionReservation("execute", "execution-a", "in_progress", {}))

    with pytest.raises(OutlookGraphRequestError, match="权限不足"):
        await IntegrationActionIdempotencyService(store).execute(
            workspace_id="workspace-a",
            actor_user_id="user-a",
            connection_id="outlook-a",
            action_id="outlook.create_draft",
            idempotency_key="run-12345678",
            request_payload={"subject": "测试"},
            operation=operation(error=OutlookGraphRequestError("权限不足")),
        )

    assert store.finish_calls == [
        (
            "execution-a",
            {"status": "failed", "error_code": "upstream_rejected"},
        )
    ]

    conflict = IntegrationActionIdempotencyService(
        FakeExecutionStore(ExecutionReservation("conflict", "execution-a", "failed", {}))
    )
    with pytest.raises(IntegrationActionIdempotencyError, match="different Outlook write content"):
        await conflict.execute(
            workspace_id="workspace-a",
            actor_user_id="user-a",
            connection_id="outlook-a",
            action_id="outlook.create_draft",
            idempotency_key="run-12345678",
            request_payload={"subject": "不同内容"},
            operation=operation({}),
        )


def test_existing_record_decisions_are_fail_closed() -> None:
    assert _existing_decision(existing_request_hash="a", requested_hash="b", status="failed") == "conflict"
    assert _existing_decision(existing_request_hash="a", requested_hash="a", status="succeeded") == "replay"
    assert _existing_decision(existing_request_hash="a", requested_hash="a", status="in_progress") == "blocked"
    assert _existing_decision(existing_request_hash="a", requested_hash="a", status="uncertain") == "blocked"
    assert _existing_decision(existing_request_hash="a", requested_hash="a", status="failed") == "execute"
    assert _existing_decision(existing_request_hash="a", requested_hash="a", status="unexpected") == "blocked"
