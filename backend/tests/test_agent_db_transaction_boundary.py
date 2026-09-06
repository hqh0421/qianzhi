from types import SimpleNamespace

import pytest

from app.core.agent.db_transaction import release_transaction_before_external_wait
from app.core.agent.runtime import AgentRuntime
from app.core.agent.tools.registry import AgentToolRegistry
from app.schemas.agent_runtime import AgentRuntimeRunRequest


class TransactionSession:
    def __init__(self, *, active=True, in_transaction=True):
        self.is_active = active
        self._in_transaction = in_transaction
        self.commits = 0
        self.rollbacks = 0

    def in_transaction(self):
        return self._in_transaction

    async def commit(self):
        self.commits += 1
        self._in_transaction = False

    async def rollback(self):
        self.rollbacks += 1
        self._in_transaction = False
        self.is_active = True


@pytest.mark.asyncio
async def test_active_transaction_is_committed_before_external_wait():
    session = TransactionSession()
    assert await release_transaction_before_external_wait(session) is True
    assert (session.commits, session.rollbacks, session.in_transaction()) == (1, 0, False)


@pytest.mark.asyncio
async def test_failed_transaction_is_rolled_back_before_external_wait():
    session = TransactionSession(active=False)
    assert await release_transaction_before_external_wait(session) is True
    assert (session.commits, session.rollbacks, session.in_transaction()) == (0, 1, False)


@pytest.mark.asyncio
async def test_no_transaction_is_a_noop():
    session = TransactionSession(in_transaction=False)
    assert await release_transaction_before_external_wait(session) is False
    assert (session.commits, session.rollbacks) == (0, 0)


@pytest.mark.asyncio
async def test_default_runtime_releases_bootstrap_transaction_before_model(monkeypatch):
    session = TransactionSession()
    config = SimpleNamespace(
        model="mock-agent",
        provider_id="mock",
        api_key="",
        max_tokens=100,
        temperature=0,
    )
    resolved = SimpleNamespace(config=config, inherited=True)

    async def load_policy(active_session, workspace_id):
        assert active_session is session
        return {}

    async def resolve_model(active_session, workspace_id, role, fallback):
        assert active_session is session
        return resolved

    async def load_registry(**kwargs):
        assert kwargs["session"] is session
        return AgentToolRegistry()

    async def model(*args, **kwargs):
        assert session.in_transaction() is False
        assert session.commits == 1
        return "done", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr("app.core.agent.runtime.load_agent_model_policy", load_policy)
    monkeypatch.setattr("app.core.agent.runtime.resolve_role_model", resolve_model)
    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", load_registry)
    runtime = AgentRuntime()
    monkeypatch.setattr(runtime, "_call_model_streaming", model)

    result = await runtime.run(
        AgentRuntimeRunRequest(
            workspaceId="workspace",
            messages=[{"role": "user", "content": "hello"}],
            maxSteps=1,
        ),
        model_config=config,
        session=session,
        save_state=False,
    )
    assert result.status == "succeeded"
    assert result.content == "done"
