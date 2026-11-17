"""Durable tool contract: per-call sessions commit before the ledger records the result."""

import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from pydantic import BaseModel

from app.core.agent.engine import AIMessage, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class _FakeChatModel:
    """自研协议的桩模型：循环调 ainvoke；脚本化逻辑保留在 _generate。

    类属性里的 list/dict/set 默认值会按实例深拷贝，避免多个用例共享同一个
    可变默认（对齐原 pydantic 字段的行为）。
    """

    def __init__(self, **kwargs):
        import copy
        import typing

        # ClassVar 注解的类属性是跨用例共享的记录面（如 bind_tools 的 observed），
        # 不按实例深拷贝——对齐 pydantic 时代 ClassVar 不进实例字段的语义。
        class_vars = {
            name
            for klass in type(self).__mro__
            for name, hint in (getattr(klass, "__annotations__", None) or {}).items()
            if (isinstance(hint, str) and "ClassVar" in hint) or typing.get_origin(hint) is typing.ClassVar
        }
        for name, default in vars(type(self)).items():
            if name.startswith("_") or name in class_vars:
                continue
            if isinstance(default, (list, dict, set)) and not callable(default):
                setattr(self, name, copy.deepcopy(default))
        for key, value in kwargs.items():
            setattr(self, key, value)

    def model_copy(self, *, update=None, deep=False):
        clone = object.__new__(type(self))
        clone.__dict__.update(self.__dict__)
        if update:
            for key, value in update.items():
                setattr(clone, key, value)
        return clone

    async def ainvoke(self, messages, **kwargs):
        return self._generate(messages)


class Model(_FakeChatModel):
    @property
    def _llm_type(self):
        return "transaction-offline-model"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if messages[-1].type == "tool":
            answer = AIMessage(content="done")
        else:
            answer = AIMessage(content="", tool_calls=[{
                "id": "call-1", "name": "tx_effect", "args": {"value": "one"},
            }])
        return answer


class Input(BaseModel):
    value: str


class RecordingSession:
    def __init__(self, events):
        self.events = events

    async def commit(self):
        self.events.append("commit")

    async def rollback(self):
        self.events.append("rollback")

    async def close(self):
        self.events.append("close")


def make_factory(events):
    @asynccontextmanager
    async def factory():
        events.append("session_open")
        session = RecordingSession(events)
        try:
            yield session
        finally:
            await session.close()

    return factory


class FakeLease:
    def __init__(self, events):
        self.events = events

    async def check_owned(self):
        pass

    async def execute_tool(self, execution_key, fingerprint, tool_name, operation):
        self.events.append("ledger_started")
        result = await operation()
        self.events.append("ledger_completed")
        return result

    async def uncertain_tools(self):
        return []


class FakePersistence:
    def __init__(self, checkpointer, lease):
        self.checkpointer = checkpointer
        self._lease = lease

    @asynccontextmanager
    async def admitted_lease(self, thread_id, **kwargs):
        yield self._lease


def make_executor(events, ok=True):
    async def execute(payload, session):
        events.append("execute")
        if session is not None:
            events.append("flush")
        return AgentToolExecutionResult(ok=ok, summary="done")

    return execute


def build_agent(events, *, persistence, ok=True):
    checkpointer = InMemoryCheckpointStore()
    return create_native_agent(
        AgentDefinition(name="tx-evaluation", tools=("tx_effect",), max_steps=5),
        model=Model(), tools=[AgentToolDefinition(
            name="tx_effect", title="Effect", description="Record an effect", category="harness",
            input_model=Input, executor=make_executor(events, ok=ok),
        )], checkpointer=checkpointer, revision="tx-v1",
        persistence=FakePersistence(checkpointer, FakeLease(events)) if persistence else None,
    )


def context(**overrides):
    base = {"workspace_id": "w1", "conversation_id": "c1", "actor_user_id": "u1"}
    base.update(overrides)
    return AgentExecutionContext(**base)


def test_successful_durable_call_commits_before_ledger_completion():
    events = []
    agent = build_agent(events, persistence=True)

    async def scenario():
        factory = make_factory(events)
        return await agent.run([{"role": "user", "content": "go"}], context=context(session_factory=factory))

    result = asyncio.run(scenario())
    assert result.status == "succeeded"
    assert events.index("ledger_started") < events.index("execute")
    assert "commit" in events and "rollback" not in events
    assert events.index("commit") < events.index("ledger_completed")
    assert events.index("close") > events.index("commit")
    assert events.count("session_open") == 1


def test_failed_durable_call_rolls_back_before_ledger_completion():
    events = []
    agent = build_agent(events, persistence=True, ok=False)

    async def scenario():
        factory = make_factory(events)
        return await agent.run([{"role": "user", "content": "go"}], context=context(session_factory=factory))

    result = asyncio.run(scenario())
    assert result.status == "succeeded"
    assert "rollback" in events and "commit" not in events
    assert events.index("rollback") < events.index("ledger_completed")
    tool_messages = [message for message in result.state["messages"] if message.type == "tool"]
    assert json.loads(tool_messages[0].content)["ok"] is False


def test_durable_run_rejects_shared_session_and_accepts_factory_only():
    events = []
    agent = build_agent(events, persistence=True)

    async def scenario():
        return await agent.run(
            [{"role": "user", "content": "go"}],
            context=context(session=object(), session_factory=make_factory(events)),
        )

    with pytest.raises(ValueError):
        asyncio.run(scenario())
    assert events == []


def test_base_mode_keeps_host_session_contract():
    sentinel = object()
    seen = {}
    checkpointer = InMemoryCheckpointStore()

    async def observing(payload, session):
        seen["session"] = session
        return AgentToolExecutionResult(ok=True, summary="done")

    agent = create_native_agent(
        AgentDefinition(name="tx-evaluation", tools=("tx_effect",), max_steps=5),
        model=Model(), tools=[AgentToolDefinition(
            name="tx_effect", title="Effect", description="Record an effect", category="harness",
            input_model=Input, executor=observing,
        )], checkpointer=checkpointer, revision="tx-v1",
    )
    result = asyncio.run(agent.run([{"role": "user", "content": "go"}], context=context(session=sentinel)))
    assert result.status == "succeeded"
    assert seen["session"] is sentinel
