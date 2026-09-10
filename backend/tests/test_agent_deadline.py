import asyncio

import pytest

from app.core.agent.abort import AbortError, AbortSignal, await_with_abort


@pytest.mark.asyncio
async def test_deadline_wakes_waiters_with_stable_reason() -> None:
    signal = AbortSignal()
    signal.set_deadline(0.01)

    await signal.wait()

    assert signal.is_aborted is True
    assert signal.reason == "deadline_exceeded"
    assert signal.remaining_seconds == 0


def test_child_budget_cannot_extend_an_earlier_deadline() -> None:
    signal = AbortSignal()
    signal.set_deadline(10)
    first_deadline = signal.deadline_monotonic

    signal.set_deadline(30)

    assert signal.deadline_monotonic == first_deadline


@pytest.mark.asyncio
async def test_abortable_boundary_cancels_inflight_operation() -> None:
    cancelled = asyncio.Event()

    async def operation() -> None:
        try:
            await asyncio.sleep(60)
        finally:
            cancelled.set()

    signal = AbortSignal()
    signal.set_deadline(0.01)

    with pytest.raises(AbortError, match="deadline_exceeded"):
        await await_with_abort(operation(), signal, context="test_operation")

    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_deadline_wait_rechecks_an_early_timer_callback(monkeypatch) -> None:
    signal = AbortSignal(deadline_monotonic=10.0)
    monotonic_values = iter((9.0, 9.0, 9.5, 10.0))
    timer_calls = 0

    async def early_timeout(awaitable, *, timeout):
        nonlocal timer_calls
        timer_calls += 1
        awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr("app.core.agent.abort._monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr("app.core.agent.abort.asyncio.wait_for", early_timeout)

    await signal.wait()

    assert timer_calls == 1
    assert signal.reason == "deadline_exceeded"
