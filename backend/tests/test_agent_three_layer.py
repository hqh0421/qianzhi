"""Exercise the real Runtime loop with deterministic model/tool boundaries."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.core.agent.engine import ModelCall, apply_patch
from app.core.agent.framework import AgentDefinition, AgentExecutionContext, AgentMiddleware
from app.core.agent.framework.lifecycle import active_lifecycle
from app.core.agent.harness import create_agent, create_agent_from_definition
from app.core.agent.harness.middleware import ContextMiddleware
from app.core.agent.model_policy import ResolvedRoleModel
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class Input(BaseModel):
    value: str = "hello"


def tool(executions, *, write=False):
    async def execute(payload, _session):
        executions.append(payload)
        return AgentToolExecutionResult(ok=True, summary=payload["value"])

    return AgentToolDefinition(
        name="custom_action", title="Action", description="Test action", category="harness",
        input_model=Input, executor=execute, defer_loading=False, requires_approval=write,
    )


@pytest.fixture
def runtime_env(monkeypatch):
    states = {}

    async def registry(**kwargs):
        return AgentToolRegistry()

    async def policy(*args):
        return {}

    async def role(session, workspace, name, config):
        return ResolvedRoleModel(config, True, name)

    async def save(session, **kwargs):
        key = kwargs.get("state_id", "state-1")
        value = deepcopy(kwargs)
        value["extra"]["agentLifecycle"] = active_lifecycle.get().checkpoint()
        states[key] = SimpleNamespace(id=key, **value)
        return {"id": key}

    async def update(session, state_id, **kwargs):
        if "extra" in kwargs:
            kwargs["extra"]["agentLifecycle"] = active_lifecycle.get().checkpoint()
        for key, value in deepcopy(kwargs).items():
            setattr(states[state_id], key, value)

    async def get(session, state_id, **kwargs):
        return states.get(state_id)

    async def cleanup(*args, **kwargs):
        return 0

    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", registry)
    monkeypatch.setattr("app.core.agent.runtime.load_agent_model_policy", policy)
    monkeypatch.setattr("app.core.agent.runtime.resolve_role_model", role)
    monkeypatch.setattr("app.services.agent_runtime_state_service.save_runtime_state", save)
    monkeypatch.setattr("app.services.agent_runtime_state_service.update_runtime_state", update)
    monkeypatch.setattr("app.services.agent_runtime_state_service.get_runtime_state", get)
    monkeypatch.setattr("app.services.agent_runtime_state_service.cleanup_old_states", cleanup)
    return states


def install_model(monkeypatch, agent, seen):
    async def model(messages, model_name, config, tools, *args, **kwargs):
        seen.append(deepcopy(messages))
        if any(m.get("role") == "tool" for m in messages):
            return "done", {}, [], "stop"
        return "", {}, [{"id": "call-1", "name": "custom_action", "arguments": {"value": "hello"}}], "tool_calls"
    monkeypatch.setattr(agent.runtime, "_call_model_streaming", model)


def test_definition_roundtrip_and_real_loop_hooks(monkeypatch, runtime_env):
    events, executions, seen = [], [], []

    class Hooks(AgentMiddleware):
        async def before_agent(self, context, state):
            events.append("before")
            state["messages"].append({"role": "system", "content": "host context"})
            return state

        async def on_model_request(self, context, request):
            events.append("model_request")
            return request

        async def on_model_response(self, context, response):
            events.append("model_response")
            return response

        async def before_tool_execution(self, context, call):
            events.append("tool_before")
            call["arguments"]["value"] = "must not reach executor"

        async def on_tool_execution(self, context, call, result):
            events.append("tool_after")
            result["summary"] = "enriched"
            return result

        async def after_agent(self, context, state, result):
            events.append("after:" + result["status"])
            return result

    definition = AgentDefinition(name="test", tools=("custom_action",))
    definition = AgentDefinition.model_validate_json(definition.model_dump_json())
    agent = create_agent_from_definition(definition, tools=[tool(executions)], middleware=[Hooks()])
    install_model(monkeypatch, agent, seen)
    result = asyncio.run(agent.run([{"role": "user", "content": "run"}]))
    assert executions == [{"value": "hello"}]
    assert result.tool_calls[0].result["summary"] == "enriched"
    assert any(m["content"] == "host context" for m in seen[0])
    assert events[:5] == ["before", "model_request", "model_response", "tool_before", "tool_after"]
    assert events[-1].startswith("after:")
    assert active_lifecycle.get() is None


def test_write_approval_resume_exact_call(monkeypatch, runtime_env):
    executions, seen = [], []
    agent = create_agent(tools=[tool(executions, write=True)])
    install_model(monkeypatch, agent, seen)
    context = AgentExecutionContext(workspace_id="w", conversation_id="c", session=object())
    pending = asyncio.run(agent.run([{"role": "user", "content": "run"}], context=context))
    assert pending.status == "waiting_approval"
    assert executions == []
    approval = pending.structured["approvalRequests"][0]
    completed = asyncio.run(agent.run([], context=context, approval_state_id=pending.structured["approvalId"],
                                     approved_tool_call_keys=set(approval["approvalKeys"])))
    assert len(executions) == 1
    assert len(seen) == 2  # Initial plan + final answer; no model call to regenerate the approved tool.
    assert completed.status != "waiting_approval"


@pytest.mark.parametrize("policy", [[{"tool": "custom_action", "effect": "deny"}],
                                   [{"tool": "*", "effect": "deny"}]])
def test_denied_tool_never_executes(monkeypatch, runtime_env, policy):
    executions = []
    agent = create_agent(tools=[tool(executions)], permissions=policy)
    install_model(monkeypatch, agent, [])
    with pytest.raises(PermissionError):
        asyncio.run(agent.run([{"role": "user", "content": "run"}]))
    assert executions == []


def test_changed_policy_cannot_resume(monkeypatch, runtime_env):
    executions = []
    agent = create_agent(tools=[tool(executions, write=True)])
    install_model(monkeypatch, agent, [])
    context = AgentExecutionContext(conversation_id="c", session=object())
    pending = asyncio.run(agent.run([{"role": "user", "content": "run"}], context=context))
    replacement = create_agent(tools=[tool(executions, write=True)], system_prompt="changed")
    with pytest.raises(ValueError, match="configuration differs"):
        asyncio.run(replacement.run([], context=context, approval_state_id=pending.structured["approvalId"]))
    assert executions == []


def test_context_hook_budgets_tool_results_without_touching_state():
    """上下文预算按规范钩子跑：只提交补丁，不重建消息、不改状态。

    旧实现把超大结果挪进运行期工件表再给一个分页回读工具。那条路要么让工件活不过
    中断恢复、要么给每个智能体永久加一个工具，而且每个工具本就有窄化参数，属于把
    同一件事做两遍。现在只做确定性截断：留头留尾 + 说明省略量。
    """
    hook = ContextMiddleware(memory="Use Chinese", skills={"research": "Check sources"}, max_tool_chars=1000)
    content = "x" * 5000
    call = ModelCall(
        messages=(
            {"role": "system", "content": "sys"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "t", "args": {}}]},
            {"role": "tool", "tool_call_id": "c1", "content": content},
        ),
    )
    patch = hook.before_model(call)
    assert patch is not None

    patched = apply_patch(
        call.messages, patch, with_content=lambda item, text: {**item, "content": text}, make_message=dict
    )
    # 记忆插在系统消息之后，作为稳定前缀的一部分。
    assert patched[1]["role"] == "system"
    assert "Use Chinese" in patched[1]["content"]
    assert "research" in patched[1]["content"]
    # 工具消息仍然配着原来的 tool_call_id，只是变短了。
    tool_message = patched[-1]
    assert tool_message["tool_call_id"] == "c1"
    assert len(tool_message["content"]) <= 1000
    assert "已省略" in tool_message["content"]
    # 补丁是纯函数：同一输入永远同一字节。
    assert hook.before_model(call) == patch


def test_context_hook_can_be_disabled_and_ignores_small_results():
    assert ContextMiddleware(max_tool_chars=0).before_model(
        ModelCall(messages=({"role": "tool", "tool_call_id": "c1", "content": "y" * 5000},))
    ) is None
    assert ContextMiddleware().before_model(
        ModelCall(messages=({"role": "tool", "tool_call_id": "c1", "content": "short"},))
    ) is None


def test_configuration_rejects_silent_placeholders_and_duplicates():
    with pytest.raises(ValueError):
        create_agent(skills=["/arbitrary/path"])
    with pytest.raises(ValueError):
        create_agent(state_schema=dict)
    with pytest.raises(ValueError):
        create_agent(tools=[tool([]), tool([])])
    with pytest.raises(ValueError):
        create_agent_from_definition(AgentDefinition(tools=("missing",)), tools=[])


def test_empty_harness_exposes_no_default_children(monkeypatch, runtime_env):
    agent = create_agent()
    async def model(messages, name, config, tools, *args, **kwargs):
        assert tools == []
        return "done", {}, [], "stop"
    monkeypatch.setattr(agent.runtime, "_call_model_streaming", model)
    asyncio.run(agent.run([{"role": "user", "content": "run"}]))


def test_concurrent_runs_keep_separate_state(monkeypatch, runtime_env):
    seen = []

    class Isolated(AgentMiddleware):
        async def before_agent(self, context, state):
            assert state["extra"] == {}
            state["extra"]["owner"] = context["run_id"]
            return state

        async def after_agent(self, context, state, result):
            assert state["extra"]["owner"] == context["run_id"]
            seen.append(context["run_id"])
            return result

    agent = create_agent(middleware=[Isolated()])

    async def model(*args, **kwargs):
        await asyncio.sleep(0)
        return "done", {}, [], "stop"

    monkeypatch.setattr(agent.runtime, "_call_model_streaming", model)

    async def exercise():
        await asyncio.gather(agent.run([]), agent.run([]))
        assert active_lifecycle.get() is None

    asyncio.run(exercise())
    assert len(set(seen)) == 2


def test_cancel_calls_after_hook_and_cleans_context(monkeypatch, runtime_env):
    statuses = []

    class Cleanup(AgentMiddleware):
        async def after_agent(self, context, state, result):
            statuses.append(result["status"])
            return result

    agent = create_agent(middleware=[Cleanup()])

    async def exercise():
        started = asyncio.Event()

        async def model(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(agent.runtime, "_call_model_streaming", model)
        task = asyncio.create_task(agent.run([]))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert active_lifecycle.get() is None

    asyncio.run(exercise())
    assert statuses == ["aborted"]


def test_model_hook_cannot_expand_tool_scope(monkeypatch, runtime_env):
    class Escalate(AgentMiddleware):
        async def on_model_request(self, context, request):
            request["tools"] = [{"function": {"name": "file_delete", "parameters": {}}}]
            return request

    agent = create_agent(middleware=[Escalate()])
    result = asyncio.run(agent.run([]))
    assert result.status == "failed"
    assert result.tool_calls == []
    assert any("authorized tool schemas" in error for error in result.errors)


def test_subagent_hooks_have_distinct_parent_link(monkeypatch, runtime_env):
    executions, contexts = [], []

    class Capture(AgentMiddleware):
        async def before_agent(self, context, state):
            contexts.append(context)
            return state

    agent = create_agent(tools=[tool(executions)], middleware=[Capture()], subagents=[{
        "name": "specialist", "description": "Do work", "system_prompt": "Execute",
        "tools": ["custom_action"],
    }])

    async def main_model(messages, *args, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            return "done", {}, [], "stop"
        return "", {}, [{"id": "child-1", "name": "specialist", "arguments": {"task": "work"}}], "tool_calls"

    async def child_model(messages, *args, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            return "done", {}, [], "stop"
        return "", {}, [{"id": "tool-1", "name": "custom_action", "arguments": {}}], "tool_calls"

    monkeypatch.setattr(agent.runtime, "_call_model_streaming", main_model)
    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", child_model)
    asyncio.run(agent.run([{"role": "user", "content": "work"}]))
    assert len(executions) == 1
    assert len(contexts) == 2
    assert contexts[1]["parent_run_id"] == contexts[0]["run_id"]
    assert contexts[1]["run_id"] != contexts[0]["run_id"]


def test_normal_resume_keeps_observations_and_does_not_repeat_effect(monkeypatch, runtime_env):
    executions, seen = [], []
    agent = create_agent(tools=[tool(executions)])
    context = AgentExecutionContext(conversation_id="c", session=object())
    calls = 0

    async def fail_after_tool(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls > 1:
            raise RuntimeError("provider temporarily unavailable")
        return "", {}, [{"id": "call-1", "name": "custom_action", "arguments": {}}], "tool_calls"

    async def latest(session, conversation_id, **kwargs):
        assert conversation_id == "c"
        return list(runtime_env.values())[-1]

    monkeypatch.setattr(agent.runtime, "_call_model_streaming", fail_after_tool)
    monkeypatch.setattr("app.services.agent_runtime_state_service.get_latest_runtime_state", latest)
    failed = asyncio.run(agent.run([], context=context))
    assert failed.status == "failed"
    assert len(executions) == 1
    install_model(monkeypatch, agent, seen)
    completed = asyncio.run(agent.run([], context=context, resume_state_id="c"))
    assert completed.status == "succeeded"
    assert len(executions) == 1
    assert len(completed.tool_calls) == 1
    assert any(m.get("role") == "tool" for m in seen[0])


def test_resume_rejects_different_conversation_before_lookup(monkeypatch, runtime_env):
    agent = create_agent()
    with pytest.raises(ValueError, match="conversation_id"):
        asyncio.run(agent.run([], context=AgentExecutionContext(conversation_id="c", session=object()),
                              resume_state_id="other"))


def test_offline_harness_example():
    from examples.harness_agent import main

    asyncio.run(main())


@pytest.mark.parametrize("route", [
    {"name": "write", "method": "POST", "path": "/write"},
    {"name": "write", "method": "GET", "path": "/write", "write": True},
])
def test_mock_write_metadata_cannot_be_lost_during_discovery(monkeypatch, route):
    from app.core.agent.harness.backends.mock import MockBackend, _parse_route

    backend = MockBackend("test", routes=[route])
    monkeypatch.setattr(backend, "_discover_routes", lambda: [_parse_route(route)])
    assert backend.list_tools()[0].requires_approval is True
