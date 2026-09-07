import asyncio

import pytest

from app.core.agent.runtime import _parallel_subagent_limit, _run_with_isolated_session
from app.core.agent.subagent import SubAgentDefinition, SubAgentRegistry


def _registry() -> SubAgentRegistry:
    registry = SubAgentRegistry()
    registry.register(SubAgentDefinition("research", "", "", [], concurrency_mode="read_only"))
    registry.register(SubAgentDefinition("knowledge", "", "", [], concurrency_mode="read_only"))
    registry.register(SubAgentDefinition("workflow", "", "", [], concurrency_mode="serial"))
    return registry


def test_parallel_read_only_workers_are_bounded_by_supervisor_limit() -> None:
    calls = [
        {"name": "research", "arguments": {"task": "外部事实"}},
        {"name": "knowledge", "arguments": {"task": "内部资料"}},
    ]

    assert _parallel_subagent_limit(
        calls,
        registry=_registry(),
        requested_limit=3,
        has_isolated_sessions=True,
    ) == 2


def test_side_effecting_or_mixed_worker_batch_stays_serial() -> None:
    calls = [
        {"name": "research", "arguments": {"task": "调研"}},
        {"name": "workflow", "arguments": {"task": "修改工作流"}},
    ]

    assert _parallel_subagent_limit(
        calls,
        registry=_registry(),
        requested_limit=3,
        has_isolated_sessions=True,
    ) == 1


def test_parallel_workers_require_isolated_sessions() -> None:
    calls = [
        {"name": "research", "arguments": {"task": "A"}},
        {"name": "knowledge", "arguments": {"task": "B"}},
    ]

    assert _parallel_subagent_limit(
        calls,
        registry=_registry(),
        requested_limit=3,
        has_isolated_sessions=False,
    ) == 1


@pytest.mark.asyncio
async def test_parallel_workers_receive_distinct_sessions_and_cleanup() -> None:
    class Session:
        def __init__(self) -> None:
            self.rolled_back = False
            self.closed = False

        async def rollback(self) -> None:
            self.rolled_back = True

        async def close(self) -> None:
            self.closed = True

    sessions: list[Session] = []

    def factory() -> Session:
        session = Session()
        sessions.append(session)
        return session

    gate = asyncio.Event()
    entered = 0

    async def operation(session: Session) -> int:
        nonlocal entered
        entered += 1
        if entered == 2:
            gate.set()
        await asyncio.wait_for(gate.wait(), timeout=1)
        return id(session)

    results = await asyncio.gather(
        _run_with_isolated_session(factory, operation),
        _run_with_isolated_session(factory, operation),
    )

    assert len(set(results)) == 2
    assert len(sessions) == 2
    assert all(session.rolled_back and session.closed for session in sessions)
