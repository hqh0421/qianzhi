"""Runtime-level environment quota regressions (H06 batch 3: quota sinking).

The per-run budget lives in AgentToolRegistry.execute, so platform-owned tools
are quota-governed in both runtimes without any harness-side tool wrapping.
"""

import asyncio
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from app.config import settings
from app.core.agent.engine import InMemoryCheckpointStore
from app.core.agent.environment_quota import (
    EnvironmentQuota,
    RunResourceBudget,
    resolve_agent_environment_quota,
)
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class _FakeChatModel:
    """自研协议的桩模型：循环调 ainvoke；脚本化逻辑保留在 _generate。

    类属性里的 list/dict/set 默认值会按实例深拷贝，避免多个用例共享同一个
    可变默认（对齐原 pydantic 字段的行为）。
    """

    def __init__(self, **kwargs):
        import copy

        for name, default in vars(type(self)).items():
            if name.startswith("_"):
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
        result = self._generate(messages)
        return result.generations[0].message
class LooseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str | None = None
    file_id: str | None = None
    path: str | None = None
    value: str | None = None


def make_tool(name: str, record: list, *, result_size: int | None = None) -> AgentToolDefinition:
    async def executor(payload: dict[str, Any], session: Any) -> AgentToolExecutionResult:
        record.append((name, dict(payload)))
        data: dict[str, Any] = {}
        if result_size is not None:
            data["size"] = result_size
        return AgentToolExecutionResult(ok=True, summary=f"{name} ok", data=data)

    return AgentToolDefinition(
        name=name,
        title=name,
        description=name,
        category="file" if name.startswith("file_") else "test",
        input_model=LooseInput,
        executor=executor,
    )


def build_registry(record: list) -> AgentToolRegistry:
    registry = AgentToolRegistry()
    registry.register(make_tool("file_write", record))
    registry.register(make_tool("file_read", record, result_size=100))
    registry.register(make_tool("web_fetch", record))
    registry.register(make_tool("unrelated_tool", record))
    return registry


def run(coro):
    return asyncio.run(coro)


# ── registry-level enforcement ───────────────────────────────────────────────


def test_quota_rejects_before_side_effect_and_accounts_reads():
    record: list = []
    registry = build_registry(record)
    budget = RunResourceBudget(quota=EnvironmentQuota(max_file_operations=2, max_file_bytes=10_000))
    registry.attach_resource_budget(budget)

    first = run(registry.execute("file_write", {"content": "abc"}))
    second = run(registry.execute("file_read", {"file_id": "f1"}))
    third = run(registry.execute("file_write", {"content": "xyz"}))
    assert first.ok and second.ok
    assert third.ok is False and "额度" in third.summary
    # the rejected call never reached the underlying executor
    assert [name for name, _ in record] == ["file_write", "file_read"]
    # write bytes are reserved up front, read bytes added from the result size
    assert budget.snapshot() == {"fileOperations": 2, "fileBytes": 103, "networkRequests": 0}


def test_quota_rejection_survives_validation_stage():
    record: list = []
    registry = build_registry(record)
    registry.attach_resource_budget(RunResourceBudget(quota=EnvironmentQuota(max_file_operations=1)))
    run(registry.execute("file_write", {"content": "x"}))
    rejected = run(registry.execute("file_write", {"content": "y", "bogus": 1}))
    assert rejected.ok is False and "额度" in rejected.summary
    assert len(record) == 1


def test_write_byte_budget_blocks_before_executor():
    record: list = []
    registry = build_registry(record)
    registry.attach_resource_budget(RunResourceBudget(quota=EnvironmentQuota(max_file_bytes=100)))
    first = run(registry.execute("file_write", {"content": "x" * 60}))
    second = run(registry.execute("file_write", {"content": "x" * 60}))
    assert first.ok and second.ok is False
    assert len([item for item in record if item[0] == "file_write"]) == 1


def test_network_and_unclassified_tools_are_budgeted_separately():
    record: list = []
    registry = build_registry(record)
    registry.attach_resource_budget(RunResourceBudget(quota=EnvironmentQuota(max_network_requests=1)))
    assert run(registry.execute("web_fetch", {"path": "x"})).ok
    rejected = run(registry.execute("web_fetch", {"path": "x"}))
    assert rejected.ok is False
    # unclassified tools are not quota-governed
    assert run(registry.execute("unrelated_tool", {"value": "x"})).ok
    snapshot = registry._resource_budget.snapshot()
    assert snapshot["networkRequests"] == 1 and snapshot["fileOperations"] == 0


def test_filtered_registry_inherits_budget():
    record: list = []
    registry = build_registry(record)
    budget = RunResourceBudget(quota=EnvironmentQuota(max_file_operations=1))
    registry.attach_resource_budget(budget)
    child = registry.filtered({"file_write", "web_fetch"})
    assert run(child.execute("file_write", {"content": "x"})).ok
    rejected = run(child.execute("file_write", {"content": "x"}))
    assert rejected.ok is False
    assert child._resource_budget is budget


def test_settings_resolver_gates_enforcement():
    record: list = []
    assert resolve_agent_environment_quota() is None
    registry = build_registry(record)
    run(registry.execute("file_write", {"content": "x"}))
    run(registry.execute("file_write", {"content": "x"}))
    run(registry.execute("file_write", {"content": "x"}))
    assert len(record) == 3

    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(settings, "agent_environment_quota_enabled", True)
        monkey.setattr(settings, "agent_environment_quota_max_file_operations", 2)
        quota = resolve_agent_environment_quota()
        assert quota is not None and quota.max_file_operations == 2
    finally:
        monkey.undo()


# ── legacy runtime seam ──────────────────────────────────────────────────────


def test_legacy_runtime_applies_quota_from_settings(monkeypatch):
    from app.core.agent.runtime import AgentRuntime
    from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeToolConfig

    record: list = []

    async def load_registry(**kwargs):
        return build_registry(record)

    async def model(*args, **kwargs):
        return "done", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"

    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", load_registry)
    monkeypatch.setattr("app.core.agent.runtime.resolve_role_model", _stub_role_model)
    monkeypatch.setattr("app.core.agent.runtime.load_agent_model_policy", _stub_policy)
    monkeypatch.setattr(AgentRuntime, "_call_model_streaming", model)
    monkeypatch.setattr(settings, "agent_environment_quota_enabled", True)
    monkeypatch.setattr(settings, "agent_environment_quota_max_file_operations", 2)

    calls = {"model": 0}

    async def scripted_model(*args, **kwargs):
        calls["model"] += 1
        if calls["model"] >= 5:
            return "done", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"
        return "", {"prompt": 1, "completion": 1, "total": 2}, [
            {"id": f"c{calls['model']}", "name": "file_read", "arguments": {"file_id": "f1"}}
        ], "tool_calls"

    monkeypatch.setattr(AgentRuntime, "_call_model_streaming", scripted_model)
    runtime = AgentRuntime()
    request = AgentRuntimeRunRequest(
        messages=[AgentRuntimeMessage(role="user", content="loop tools")],
        tools=[AgentRuntimeToolConfig(name="file_read")],
        maxSteps=8,
    )
    result = run(
        runtime.run(
            request,
            model_config=None,
            save_state=False,
        )
    )
    assert result.status == "succeeded"
    # the model asked for file_read five times; only two may reach the executor
    assert len([item for item in record if item[0] == "file_read"]) == 2


async def _stub_role_model(session, workspace_id, role, model_config):
    from types import SimpleNamespace

    return SimpleNamespace(config=SimpleNamespace(model="mock-agent"), inherited=True)


async def _stub_policy(session, workspace_id):
    return {}


# ── native adapter seam ──────────────────────────────────────────────────────


def test_native_factory_attaches_budget_to_execution_registry():
    pytest.importorskip("langchain_core", reason="Install the agent runtime dependencies to run native adapter tests")

    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    from app.core.agent.framework import AgentDefinition, AgentExecutionContext
    from app.core.agent.harness import create_native_agent

    record: list = []

    class Model(_FakeChatModel):
        @property
        def _llm_type(self):
            return "quota-native-test"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if any(message.type == "tool" for message in messages):
                message = AIMessage(content="done")
            else:
                message = AIMessage(
                    content="",
                    tool_calls=[{"id": "c1", "name": "file_write", "args": {"content": "x"}}],
                )
            return ChatResult(generations=[ChatGeneration(message=message)])

    class TwoCallModel(Model):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if sum(1 for m in messages if m.type == "tool") >= 2:
                message = AIMessage(content="done")
            else:
                message = AIMessage(
                    content="",
                    tool_calls=[{"id": f"c{len(record) + 1}", "name": "file_read", "args": {"file_id": "f1"}}],
                )
            return ChatResult(generations=[ChatGeneration(message=message)])

    budget = RunResourceBudget(quota=EnvironmentQuota(max_file_operations=1))
    agent = create_native_agent(
        AgentDefinition(name="quota-native", tools=("file_read",)),
        model=TwoCallModel(),
        tools=[make_tool("file_read", record, result_size=100)],
        checkpointer=InMemoryCheckpointStore(),
        revision="quota-v1",
        resource_budget=budget,
    )
    context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
    result = run(agent.run([{"role": "user", "content": "go"}], context=context))
    assert result.status == "succeeded"
    # the model requested file_read twice in one run; only the first call may
    # reach the executor, the second is rejected by the shared run budget
    assert len([item for item in record if item[0] == "file_read"]) == 1
    tool_completed = [event for event in result.events if event.type == "tool" and event.phase == "completed"]
    assert len(tool_completed) == 2
    assert tool_completed[0].status == "succeeded"
    assert tool_completed[1].status == "failed"
    assert budget.snapshot()["fileOperations"] == 1


# ── observability (H06 batch 5) ──────────────────────────────────────────────


def test_usage_payload_carries_consumption_and_limits():
    budget = RunResourceBudget(quota=EnvironmentQuota(max_file_operations=3, max_file_bytes=500))
    budget.file_operations = 2
    budget.file_bytes = 120
    usage = budget.usage()
    assert usage["fileOperations"] == 2
    assert usage["fileBytes"] == 120
    assert usage["networkRequests"] == 0
    assert usage["limits"] == {"maxFileOperations": 3, "maxFileBytes": 500, "maxNetworkRequests": 10}


def test_legacy_response_exposes_environment_quota(monkeypatch):
    from app.core.agent.runtime import AgentRuntime
    from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeToolConfig

    record: list = []

    async def load_registry(**kwargs):
        return build_registry(record)

    calls = {"model": 0}

    async def scripted_model(*args, **kwargs):
        calls["model"] += 1
        if calls["model"] >= 3:
            return "done", {"prompt": 1, "completion": 1, "total": 2}, [], "stop"
        return "", {"prompt": 1, "completion": 1, "total": 2}, [
            {"id": f"c{calls['model']}", "name": "file_read", "arguments": {"file_id": "f1"}}
        ], "tool_calls"

    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", load_registry)
    monkeypatch.setattr("app.core.agent.runtime.resolve_role_model", _stub_role_model)
    monkeypatch.setattr("app.core.agent.runtime.load_agent_model_policy", _stub_policy)
    monkeypatch.setattr(AgentRuntime, "_call_model_streaming", scripted_model)
    monkeypatch.setattr(settings, "agent_environment_quota_enabled", True)

    runtime = AgentRuntime()
    request = AgentRuntimeRunRequest(
        messages=[AgentRuntimeMessage(role="user", content="loop tools")],
        tools=[AgentRuntimeToolConfig(name="file_read")],
        maxSteps=6,
    )
    result = run(runtime.run(request, model_config=None, save_state=False))
    usage = result.structured.get("environmentQuota")
    assert usage is not None, "quota usage must be observable on the public response"
    assert usage["fileOperations"] == 2
    assert usage["limits"]["maxFileOperations"] == 40
    # disabled quota must not attach the field at all
    monkeypatch.setattr(settings, "agent_environment_quota_enabled", False)
    calls["model"] = 0
    record.clear()
    result_off = run(
        AgentRuntime().run(
            AgentRuntimeRunRequest(
                messages=[AgentRuntimeMessage(role="user", content="q")],
                tools=[AgentRuntimeToolConfig(name="file_read")],
                maxSteps=6,
            ),
            model_config=None,
            save_state=False,
        )
    )
    assert "environmentQuota" not in result_off.structured


def test_native_terminal_event_and_whitelist_carry_usage():
    pytest.importorskip("langchain_core", reason="Install the agent runtime dependencies to run native adapter tests")

    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    from app.core.agent.framework import AgentDefinition, AgentExecutionContext
    from app.core.agent.harness import create_native_agent
    from app.services.agent_event_store import _safe_event_detail

    record: list = []

    class Model(_FakeChatModel):
        @property
        def _llm_type(self):
            return "usage-native-test"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if any(message.type == "tool" for message in messages):
                message = AIMessage(content="done")
            else:
                message = AIMessage(
                    content="",
                    tool_calls=[{"id": "c1", "name": "file_read", "args": {"file_id": "f1"}}],
                )
            return ChatResult(generations=[ChatGeneration(message=message)])

    budget = RunResourceBudget(quota=EnvironmentQuota(max_file_operations=5))
    agent = create_native_agent(
        AgentDefinition(name="usage-native", tools=("file_read",)),
        model=Model(),
        tools=[make_tool("file_read", record, result_size=100)],
        checkpointer=InMemoryCheckpointStore(),
        revision="usage-v1",
        resource_budget=budget,
    )
    context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
    result = run(agent.run([{"role": "user", "content": "go"}], context=context))
    terminal = [event for event in result.events if event.type == "run" and event.phase == "completed"][-1]
    assert terminal.detail["environment"]["fileOperations"] == 1
    assert terminal.detail["environment"]["limits"]["maxFileOperations"] == 5

    persisted = _safe_event_detail(terminal)
    assert persisted["environment"] == terminal.detail["environment"]
    # no budget -> no environment detail at all
    bare = create_native_agent(
        AgentDefinition(name="usage-bare", tools=("file_read",)),
        model=Model(),
        tools=[make_tool("file_read", record, result_size=100)],
        checkpointer=InMemoryCheckpointStore(),
        revision="usage-v1",
    )
    bare_result = run(bare.run([{"role": "user", "content": "go"}], context=context))
    bare_terminal = [event for event in bare_result.events if event.type == "run" and event.phase == "completed"][-1]
    assert "environment" not in bare_terminal.detail
