import asyncio
import json

import pytest
from pydantic import BaseModel

from app.core.agent.abort import AbortSignal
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
    fail: bool = False
    request_tool: bool = False

    @property
    def _llm_type(self):
        return "event-test"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.fail:
            raise RuntimeError("model failed")
        if self.request_tool and not any(message.type == "tool" for message in messages):
            message = AIMessage(content="", tool_calls=[{"id": "c1", "name": "action", "args": {"value": "x"}}])
        else:
            message = AIMessage(content="done")
        return message


class Input(BaseModel):
    value: str


def context(events, abort_signal=None, event_store=None):
    return AgentExecutionContext(
        workspace_id="w",
        conversation_id="c",
        actor_user_id="u",
        progress_callback=events.append if hasattr(events, "append") else events,
        abort_signal=abort_signal,
        event_store=event_store,
    )


@pytest.mark.asyncio
async def test_success_events_have_stable_sequence_and_match_result():
    emitted = []
    agent = create_native_agent(
        AgentDefinition(name="events"),
        model=Model(),
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    result = await agent.run([{"role": "user", "content": "go"}], context=context(emitted))
    assert result.status == "succeeded"
    assert emitted == [item.model_dump() for item in result.events]
    assert [item.sequence for item in result.events] == list(range(1, len(result.events) + 1))
    assert [(item.type, item.phase, item.status) for item in result.events] == [
        ("run", "started", "running"),
        ("model", "started", "running"),
        ("model", "completed", "succeeded"),
        ("run", "completed", "succeeded"),
    ]
    assert result.events[0].detail["prompt"] == {
        "content_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "chars": 0,
    }


@pytest.mark.asyncio
async def test_event_store_is_awaited_before_progress_delivery():
    delivery_order = []

    class Store:
        async def append(self, event, *, context, thread_id):
            assert (context.workspace_id, context.conversation_id, context.actor_user_id) == ("w", "c", "u")
            delivery_order.append(("store", thread_id, event.sequence))

    def progress(event):
        delivery_order.append(("progress", event["sequence"]))

    agent = create_native_agent(
        AgentDefinition(name="events"),
        model=Model(),
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    result = await agent.run([{"role": "user", "content": "go"}], context=context(progress, event_store=Store()))
    assert [item[-1] for item in delivery_order[::2]] == [item.sequence for item in result.events]
    assert all(delivery_order[index][0] == "store" for index in range(0, len(delivery_order), 2))
    assert all(delivery_order[index][0] == "progress" for index in range(1, len(delivery_order), 2))


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool_ok", "tool_status"), [(True, "succeeded"), (False, "failed")])
async def test_approval_and_tool_events_map_to_platform_statuses(tool_ok, tool_status):
    async def execute(payload, session):
        return AgentToolExecutionResult(ok=tool_ok, summary=payload["value"])

    emitted = []
    agent = create_native_agent(
        AgentDefinition(name="events", tools=("action",)),
        model=Model(request_tool=True),
        tools=[
            AgentToolDefinition(
                name="action",
                title="Action",
                description="Act",
                category="test",
                input_model=Input,
                executor=execute,
                requires_approval=True,
            )
        ],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    pending = await agent.run([{"role": "user", "content": "go"}], context=context(emitted))
    assert pending.status == "waiting_approval"
    assert any(item.type == "approval" and item.status == "waiting_approval" for item in pending.events)
    emitted.clear()
    result = await agent.resume({pending.interrupts[0].id: "approve"}, context=context(emitted))
    assert result.status == "succeeded"
    assert [(item.type, item.phase, item.status) for item in result.events if item.type == "tool"] == [
        ("tool", "started", "running"),
        ("tool", "completed", tool_status),
    ]


@pytest.mark.asyncio
async def test_public_native_approval_is_scope_and_key_bound():
    executions = []

    async def execute(payload, session):
        executions.append(payload["value"])
        return AgentToolExecutionResult(ok=True, summary="done")

    agent = create_native_agent(
        AgentDefinition(name="public-approval", tools=("action",)),
        model=Model(request_tool=True),
        tools=[
            AgentToolDefinition(
                name="action",
                title="Action",
                description="Act",
                category="test",
                input_model=Input,
                executor=execute,
                requires_approval=True,
            )
        ],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    active_context = context([])
    pending = await agent.run([{"role": "user", "content": "go"}], context=active_context)
    approval_id = f"native:{pending.thread_id}"
    approval_key = pending.interrupts[0].value["approval_key"]

    with pytest.raises(PermissionError, match="does not belong"):
        await agent.resume_public(
            approval_id="native:another-thread",
            decision="approve",
            approval_keys={approval_key},
            context=active_context,
        )
    with pytest.raises(PermissionError, match="no longer match"):
        await agent.resume_public(
            approval_id=approval_id,
            decision="approve",
            approval_keys={"stale-key"},
            context=active_context,
        )

    result = await agent.resume_public(
        approval_id=approval_id,
        decision="approve",
        approval_keys={approval_key},
        context=active_context,
    )
    assert result.status == "succeeded"
    assert executions == ["x"]


@pytest.mark.asyncio
async def test_public_native_rejection_preserves_feedback_without_execution():
    executions = []

    async def execute(payload, session):
        executions.append(payload)
        return AgentToolExecutionResult(ok=True, summary="done")

    agent = create_native_agent(
        AgentDefinition(name="public-rejection", tools=("action",)),
        model=Model(request_tool=True),
        tools=[
            AgentToolDefinition(
                name="action",
                title="Action",
                description="Act",
                category="test",
                input_model=Input,
                executor=execute,
                requires_approval=True,
            )
        ],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    active_context = AgentExecutionContext(workspace_id="w", conversation_id="reject", actor_user_id="u")
    pending = await agent.run([{"role": "user", "content": "go"}], context=active_context)
    result = await agent.resume_public(
        approval_id=f"native:{pending.thread_id}",
        decision="reject",
        feedback="改为只读查询",
        context=active_context,
    )

    assert result.status == "succeeded"
    assert executions == []
    tool_messages = [message for message in result.state["messages"] if message.type == "tool"]
    assert "改为只读查询" in json.loads(tool_messages[-1].content)["summary"]


@pytest.mark.asyncio
async def test_model_failure_always_emits_failed_terminal_event():
    emitted = []
    agent = create_native_agent(
        AgentDefinition(name="events"),
        model=Model(fail=True),
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    with pytest.raises(RuntimeError, match="model failed"):
        await agent.run([{"role": "user", "content": "go"}], context=context(emitted))
    assert emitted[-1]["type"] == "run" and emitted[-1]["status"] == "failed"
    assert sum(item["type"] == "run" and item["phase"] == "completed" for item in emitted) == 1


@pytest.mark.asyncio
async def test_cancel_maps_to_aborted_terminal_event():
    class Signal:
        is_aborted = True

        async def wait(self):
            return None

    emitted = []
    agent = create_native_agent(
        AgentDefinition(name="events"),
        model=Model(),
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )
    result = await agent.run([{"role": "user", "content": "go"}], context=context(emitted, Signal()))
    assert result.status == "aborted"
    assert emitted[-1]["status"] == "aborted"


@pytest.mark.asyncio
async def test_request_deadline_cancels_native_graph_and_emits_aborted_terminal_event(monkeypatch):
    emitted = []
    signal = AbortSignal()
    signal.set_deadline(0.01)
    agent = create_native_agent(
        AgentDefinition(name="deadline-events"),
        model=Model(),
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="v1",
    )

    async def slow_graph(*args, **kwargs):
        await asyncio.sleep(60)
        raise AssertionError("deadline should cancel the graph invocation")

    monkeypatch.setattr(agent._loop, "ainvoke", slow_graph)  # Phase 5：执行内核是自研 loop

    result = await agent.run([{"role": "user", "content": "go"}], context=context(emitted, signal))

    assert result.status == "aborted"
    assert signal.reason == "deadline_exceeded"
    assert emitted[-1]["type"] == "run"
    assert emitted[-1]["status"] == "aborted"
