import asyncio
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage
from pydantic import BaseModel

from app.core.agent.abort import AbortError
from app.core.agent.graph_runtime import GraphRunResult
from app.core.agent.postgres_persistence import (
    AgentCapacityExceededError,
    RunAlreadyActiveError,
    RunLeaseLostError,
)
from app.core.agent.subagent import SubAgentDefinition, SubAgentRegistry
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunResponse
from app.services.workspace_agent.native_runtime_service import run_native_workspace_agent
from app.services.workspace_agent.runtime_service import run_workspace_agent_runtime
from app.services.workspace_agent.step_budget import MAX_WORKSPACE_AGENT_STEPS


class Input(BaseModel):
    value: str = ""


def _tool(name: str, *, category: str = "system", deferred: bool = False) -> AgentToolDefinition:
    async def execute(payload, session):
        return AgentToolExecutionResult(ok=True, summary=name)

    return AgentToolDefinition(
        name=name,
        title=name,
        description=name,
        category=category,
        input_model=Input,
        executor=execute,
        defer_loading=deferred,
    )


def test_workspace_runtime_always_uses_native_backend(monkeypatch) -> None:
    captured = {}

    async def run_native(**kwargs):
        captured.update(kwargs)
        return AgentRuntimeRunResponse(
            content="native result",
            status="succeeded",
            model="test-model",
            tokens={},
            structured={"native": True},
        )

    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.run_native_workspace_agent",
        run_native,
    )

    result = asyncio.run(
        run_workspace_agent_runtime(
            workspace_id="w1",
            conversation_id="c1",
            trusted_actor_id="u1",
            system_prompt="system",
            history_messages=[],
            user_message="请分析这个问题",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
        )
    )

    assert result.content == "native result"
    assert result.structured["native"] is True
    assert result.structured["routeDecision"]["executionMode"] == "supervisor"
    assert captured["actor_user_id"] == "u1"
    assert captured["execution_strategy"] == "react"
    assert captured["abort_signal"].remaining_seconds is not None
    assert 0 < captured["abort_signal"].remaining_seconds <= 600.001


def test_workspace_runtime_maps_deadline_to_public_aborted_response(monkeypatch) -> None:
    async def run_native(**kwargs):
        abort_signal = kwargs["abort_signal"]
        abort_signal.abort("deadline_exceeded")
        raise AbortError("deadline_exceeded", "native_model")

    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.run_native_workspace_agent",
        run_native,
    )

    result = asyncio.run(
        run_workspace_agent_runtime(
            workspace_id="w1",
            conversation_id="c1",
            trusted_actor_id="u1",
            system_prompt="system",
            history_messages=[],
            user_message="请分析这个复杂问题",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
        )
    )

    assert result.status == "aborted"
    assert result.errors == ["deadline_exceeded"]
    assert "执行时限" in result.content


@pytest.mark.parametrize(
    ("error", "reason", "message"),
    [
        (AgentCapacityExceededError("capacity exhausted"), "agent_capacity_exceeded", "稍后重试"),
        (RunAlreadyActiveError("active"), "run_already_active", "正在执行"),
        (RunLeaseLostError("lost"), "run_lease_lost", "执行权已失效"),
    ],
)
def test_workspace_runtime_maps_native_lease_rejection_to_public_failure(
    monkeypatch,
    error,
    reason,
    message,
) -> None:
    async def run_native(**kwargs):
        raise error

    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.run_native_workspace_agent",
        run_native,
    )

    result = asyncio.run(
        run_workspace_agent_runtime(
            workspace_id="w1",
            conversation_id="c1",
            trusted_actor_id="u1",
            system_prompt="system",
            history_messages=[],
            user_message="请完成这个复杂任务",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
        )
    )

    assert result.status == "failed"
    assert result.errors == [reason]
    assert message in result.content
    if reason == "agent_capacity_exceeded":
        assert result.structured["capacityWaitMs"] == 0
        assert result.structured["retryAfterSeconds"] == 1


def test_native_workspace_backend_builds_fixed_profile_and_public_response(monkeypatch) -> None:
    registry = AgentToolRegistry()
    for tool in (
        _tool("search_tools"),
        _tool("load_tool_detail"),
        _tool("web_search", category="research"),
        _tool("external_action", deferred=True),
    ):
        registry.register(tool)
    subagents = SubAgentRegistry()
    subagents.register(
        SubAgentDefinition("research", "Research", "Use sources", ["web_search"], concurrency_mode="read_only")
    )
    captured = {}

    async def load_registry(**kwargs):
        return registry

    class FakeRuntime:
        async def run(self, messages, *, context):
            captured["messages"] = messages
            captured["context"] = context
            return GraphRunResult(
                "succeeded",
                {"messages": [AIMessage(content="native complete")]},
                (),
                thread_id="thread-1",
            )

    def create_agent(definition, **kwargs):
        captured["definition"] = definition
        captured["subagents"] = kwargs["subagents"]
        captured["persistence"] = kwargs["persistence"]
        captured["tools"] = kwargs["tools"]
        captured["middleware"] = kwargs["middleware"]
        captured["hooks"] = kwargs["hooks"]
        return FakeRuntime()

    async def release(_session):
        captured["released"] = True

    persistence = SimpleNamespace(checkpointer=object())
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_default_subagent_registry",
        lambda: subagents,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_native_agent",
        create_agent,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.release_transaction_before_external_wait",
        release,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.agent_native_runtime_resources",
        SimpleNamespace(persistence=persistence),
    )

    response = asyncio.run(
        run_native_workspace_agent(
            workspace_id="w1",
            conversation_id="c1",
            actor_user_id="u1",
            system_prompt="fixed profile",
            history_messages=[AgentRuntimeMessage(role="assistant", content="prior")],
            user_message="new task",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
            session=None,
            progress_callback=None,
            abort_signal=None,
            approval_mode="risk_only",
            approval_id=None,
            approval_decision=None,
            approved_tool_call_keys=set(),
            approval_feedback=None,
            execution_strategy="plan_and_execute",
        )
    )

    assert response.content == "native complete"
    assert response.structured["native"] is True
    assert captured["definition"].system_prompt == "fixed profile"
    assert captured["definition"].tools == (
        "research",
        "search_tools",
        "load_tool_detail",
        "write_todos",
        "external_action",
    )
    assert captured["definition"].execution_mode == "plan_and_execute"
    assert captured["subagents"][0].definition.tools == ("web_search",)
    assert [tool.name for tool in captured["tools"]] == [
        "search_tools",
        "load_tool_detail",
        "external_action",
    ]
    # 装配顺序即语义顺序：先修历史，再定结构，最后压缩内容。
    # 钩子与中间件分两条通道，但顺序仍然由同一个装配点按层排出。
    stack = captured["middleware"]
    assert [type(item).__name__ for item in stack] == [
        "RequiredPlanMiddleware",
        "DeferredToolMiddleware",
    ]
    assert stack[0].qianzhi_required_plan is True
    assert [hook.name for hook in captured["hooks"]] == [
        "patch_tool_calls",
        "context",
        "summarization",
    ]
    assert captured["messages"][-1] == {"role": "user", "content": "new task"}
    assert captured["context"].session is None
    assert captured["context"].session_factory is not None
    assert captured["released"] is True


def test_native_workspace_backend_budget_exhaustion_returns_graceful_response(monkeypatch) -> None:
    """父级步数护栏触发时必须返回友好终态回复，而不是让 SSE 流以「对话失败」终止。"""
    registry = AgentToolRegistry()
    registry.register(_tool("search_tools"))
    registry.register(_tool("load_tool_detail"))
    subagents = SubAgentRegistry()

    async def load_registry(**kwargs):
        return registry

    class ExhaustedRuntime:
        async def run(self, messages, *, context):
            raise RuntimeError("Agent model-call budget exhausted")

    def create_agent(definition, **kwargs):
        return ExhaustedRuntime()

    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_default_subagent_registry",
        lambda: subagents,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_native_agent",
        create_agent,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.release_transaction_before_external_wait",
        _release_noop,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.agent_native_runtime_resources",
        SimpleNamespace(persistence=SimpleNamespace(checkpointer=object())),
    )

    response = asyncio.run(
        run_native_workspace_agent(
            workspace_id="w1",
            conversation_id="c-budget",
            actor_user_id="u1",
            system_prompt="fixed profile",
            history_messages=[],
            user_message="今天的股市咋样",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
            session=None,
            progress_callback=None,
            abort_signal=None,
            approval_mode="risk_only",
            approval_id=None,
            approval_decision=None,
            approved_tool_call_keys=set(),
            approval_feedback=None,
            execution_strategy="plan_and_execute",
        )
    )

    assert response.status == "failed"
    assert "步数上限" in response.content
    assert response.errors == ["Agent model-call budget exhausted"]
    assert response.structured.get("native") is not True  # 未进入 map_native_run_response，无 checkpoint 泄漏


async def _release_noop(_session):
    return None


def test_native_workspace_checkpoint_identity_is_independent_of_run_budget(monkeypatch) -> None:
    """同一会话换不同预算的 prompt 不得撞 checkpoint 身份校验（2026-11-12 灰度实测缺陷）。

    binding 以 definition 为原料：resolve_workspace_agent_max_steps 按消息内容
    逐轮调档（同会话 12 步 → 10 步），烤进 definition 会让第二轮直接
    PermissionError("host revision has changed")。definition 必须持天花板
    常量，实际预算走 context.step_budget_override。
    """
    captured: list[tuple[object, object]] = []
    run_contexts: list[object] = []
    registry = AgentToolRegistry()
    registry.register(_tool("search_tools"))
    registry.register(_tool("load_tool_detail"))
    subagents = SubAgentRegistry()

    async def load_registry(**kwargs):
        return registry

    class FakeRuntime:
        async def run(self, messages, *, context):
            run_contexts.append(context)
            return GraphRunResult(
                "succeeded",
                {"messages": [AIMessage(content="ok")]},
                (),
                thread_id="thread-1",
            )

    def create_agent(definition, **kwargs):
        captured.append((definition, kwargs))
        return FakeRuntime()

    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_default_subagent_registry",
        lambda: subagents,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.create_native_agent",
        create_agent,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.release_transaction_before_external_wait",
        _release_noop,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.agent_native_runtime_resources",
        SimpleNamespace(persistence=SimpleNamespace(checkpointer=object())),
    )

    def _run(max_steps: int):
        return asyncio.run(
            run_native_workspace_agent(
                workspace_id="w1",
                conversation_id="conv-budget-stability",
                actor_user_id="u1",
                system_prompt="fixed profile",
                history_messages=[],
                user_message=f"分析这个任务 {max_steps}",
                max_steps=max_steps,
                model_config=SimpleNamespace(model="test-model"),
                session=None,
                progress_callback=None,
                abort_signal=None,
                approval_mode="risk_only",
                approval_id=None,
                approval_decision=None,
                approved_tool_call_keys=set(),
                approval_feedback=None,
                execution_strategy="react",
            )
        )

    _run(12)
    _run(10)

    assert len(captured) == 2
    definition_first, _ = captured[0]
    definition_second, _ = captured[1]
    # definition 逐轮一致（binding 稳定的充要条件），预算不进 checkpoint 身份。
    assert definition_first.model_dump() == definition_second.model_dump()
    assert definition_first.max_steps == MAX_WORKSPACE_AGENT_STEPS
    # 实际预算经 context 注入，且与请求值一致。
    assert len(run_contexts) == 2
    assert run_contexts[0].step_budget_override == 12
    assert run_contexts[1].step_budget_override == 10
