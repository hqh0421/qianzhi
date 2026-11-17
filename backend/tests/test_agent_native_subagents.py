import asyncio
import json

import pytest
from pydantic import BaseModel

from app.core.agent.abort import AbortSignal
from app.core.agent.engine import AIMessage, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.native_subagents import build_native_subagent_specs
from app.core.agent.harness import create_native_agent
from app.core.agent.native_response import map_native_run_response
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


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


class Query(BaseModel):
    query: str


class SupervisorModel(_FakeChatModel):
    bound_names: tuple[str, ...] = ()

    @property
    def _llm_type(self):
        return "native-supervisor-test"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"bound_names": tuple(tool.name for tool in tools)})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        has_tool_result = any(message.type == "tool" for message in messages)
        if self.bound_names == ("research",):
            answer = (
                AIMessage(content="supervisor done")
                if has_tool_result
                else AIMessage(
                    content="",
                    tool_calls=[{"id": "delegate-1", "name": "research", "args": {"task": "查证版本"}}],
                )
            )
        elif self.bound_names == ("web_search",):
            answer = (
                AIMessage(content="research finding")
                if has_tool_result
                else AIMessage(
                    content="",
                    tool_calls=[{"id": "search-1", "name": "web_search", "args": {"query": "version"}}],
                )
            )
        else:
            raise AssertionError(f"unexpected tool scope: {self.bound_names}")
        return answer


class ApprovalSupervisorModel(_FakeChatModel):
    bound_names: tuple[str, ...] = ()
    replay_parent_tool: bool = False

    @property
    def _llm_type(self):
        return "native-subagent-approval-test"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"bound_names": tuple(tool.name for tool in tools)})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        has_tool_result = any(message.type == "tool" for message in messages)
        if self.bound_names == ("workflow",):
            tool_results = sum(message.type == "tool" for message in messages)
            if not has_tool_result or (self.replay_parent_tool and tool_results == 1):
                answer = AIMessage(
                    content="",
                    tool_calls=[{"id": "delegate-write", "name": "workflow", "args": {"task": "更新流程"}}],
                )
            else:
                answer = AIMessage(content="supervisor approved result")
        elif self.bound_names == ("write_workflow",):
            answer = (
                AIMessage(content="workflow changed")
                if has_tool_result
                else AIMessage(
                    content="",
                    tool_calls=[
                        {"id": "write-1", "name": "write_workflow", "args": {"query": "change"}}
                    ],
                )
            )
        else:
            raise AssertionError(f"unexpected tool scope: {self.bound_names}")
        return answer


def _registry(executions):
    registry = AgentToolRegistry()

    async def search(payload, session):
        executions.append((payload["query"], session))
        return AgentToolExecutionResult(ok=True, summary="source")

    registry.register(
        AgentToolDefinition(
            name="web_search",
            title="Search",
            description="Search the web",
            category="research",
            input_model=Query,
            executor=search,
        )
    )
    return registry


def test_native_supervisor_delegates_to_isolated_first_level_subagent() -> None:
    executions = []
    stored_events = []

    class Store:
        async def append(self, event, *, context, thread_id):
            stored_events.append((context.conversation_id, thread_id, event.name, context.abort_signal))

    registry = _registry(executions)
    specs = build_native_subagent_specs(
        [SubAgentDefinition("research", "Research facts", "Be precise", ["web_search"], concurrency_mode="read_only")],
        registry,
    )
    agent = create_native_agent(
        AgentDefinition(name="supervisor", tools=("research",), max_steps=5),
        model=SupervisorModel(),
        tools=[],
        subagents=specs,
        checkpointer=InMemoryCheckpointStore(),
        revision="supervisor-v1",
    )
    sentinel_session = object()
    signal = AbortSignal()
    signal.set_deadline(30)
    result = asyncio.run(
        agent.run(
            [{"role": "user", "content": "核验版本"}],
            context=AgentExecutionContext(
                workspace_id="w1",
                conversation_id="c1",
                actor_user_id="u1",
                session=sentinel_session,
                event_store=Store(),
                abort_signal=signal,
            ),
        )
    )

    assert result.status == "succeeded"
    assert result.content == "supervisor done"
    assert executions == [("version", sentinel_session)]
    delegated = [message for message in result.state["messages"] if message.type == "tool"]
    payload = json.loads(delegated[-1].content)
    assert payload == {"ok": True, "summary": "research finding", "subagent": "research"}
    assert {conversation_id for conversation_id, _, _, _ in stored_events} == {"c1"}
    assert len({thread_id for _, thread_id, _, _ in stored_events}) == 2
    assert {id(event_signal) for _, _, _, event_signal in stored_events} == {id(signal)}


def test_native_subagent_compiler_rejects_missing_scope() -> None:
    registry = _registry([])
    with pytest.raises(ValueError, match="not registered"):
        build_native_subagent_specs(
            [SubAgentDefinition("research", "", "", ["missing"], concurrency_mode="read_only")],
            registry,
        )


@pytest.mark.parametrize(("decision", "expected_executions"), [("approve", ["change"]), ("reject", [])])
def test_native_supervisor_projects_and_resumes_nested_subagent_approval(
    decision: str,
    expected_executions: list[str],
) -> None:
    executions = []
    registry = AgentToolRegistry()

    async def write(payload, session):
        executions.append(payload["query"])
        return AgentToolExecutionResult(ok=True, summary="changed")

    registry.register(
        AgentToolDefinition(
            name="write_workflow",
            title="Write workflow",
            description="Change a workflow",
            category="workflow",
            input_model=Query,
            executor=write,
            requires_approval=True,
        )
    )
    specs = build_native_subagent_specs(
        [SubAgentDefinition("workflow", "Workflow specialist", "Change safely", ["write_workflow"])],
        registry,
    )
    agent = create_native_agent(
        AgentDefinition(name="supervisor", tools=("workflow",), max_steps=6),
        model=ApprovalSupervisorModel(),
        tools=[],
        subagents=specs,
        checkpointer=InMemoryCheckpointStore(),
        revision="supervisor-approval-v1",
    )
    context = AgentExecutionContext(workspace_id="w1", conversation_id="c1", actor_user_id="u1")

    waiting = asyncio.run(agent.run([{"role": "user", "content": "修改流程"}], context=context))
    public = map_native_run_response(waiting, model="test-model")

    assert waiting.status == "waiting_approval"
    assert executions == []
    assert public.structured["approvalRequests"][0]["tool"] == "write_workflow"
    assert public.structured["approvalRequests"][0]["subagent"] == "workflow"
    assert len(public.structured["approvalRequests"]) == 1

    completed = asyncio.run(
        agent.resume_public(
            approval_id=public.structured["approvalId"],
            decision=decision,
            approval_keys=set(public.structured["approvalRequests"][0]["approvalKeys"]),
            context=context,
        )
    )

    assert completed.status == "succeeded"
    assert completed.content == "supervisor approved result"
    assert executions == expected_executions


def test_native_subagent_reuses_completed_child_checkpoint_on_parent_tool_replay() -> None:
    executions = []
    registry = AgentToolRegistry()

    async def write(payload, session):
        executions.append(payload["query"])
        return AgentToolExecutionResult(ok=True, summary="changed")

    registry.register(
        AgentToolDefinition(
            name="write_workflow",
            title="Write workflow",
            description="Change a workflow",
            category="workflow",
            input_model=Query,
            executor=write,
            requires_approval=True,
        )
    )
    specs = build_native_subagent_specs(
        [SubAgentDefinition("workflow", "Workflow specialist", "Change safely", ["write_workflow"])],
        registry,
    )
    agent = create_native_agent(
        AgentDefinition(name="supervisor", tools=("workflow",), max_steps=8),
        model=ApprovalSupervisorModel(replay_parent_tool=True),
        tools=[],
        subagents=specs,
        checkpointer=InMemoryCheckpointStore(),
        revision="supervisor-replay-v1",
    )
    context = AgentExecutionContext(workspace_id="w1", conversation_id="replay", actor_user_id="u1")
    waiting = asyncio.run(agent.run([{"role": "user", "content": "修改流程"}], context=context))
    public = map_native_run_response(waiting, model="test-model")

    completed = asyncio.run(
        agent.resume_public(
            approval_id=public.structured["approvalId"],
            decision="approve",
            approval_keys=set(public.structured["approvalRequests"][0]["approvalKeys"]),
            context=context,
        )
    )

    assert completed.status == "succeeded"
    assert executions == ["change"]


class LoopingChildModel(_FakeChatModel):
    """子代理永不收敛：每轮都继续发起工具调用，直到命中步数护栏。"""

    bound_names: tuple[str, ...] = ()

    @property
    def _llm_type(self):
        return "native-subagent-loop-test"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"bound_names": tuple(tool.name for tool in tools)})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.bound_names == ("research",):
            # 父级：第一次委派，收到子代理降级结果后正常收尾。
            has_tool_result = any(message.type == "tool" for message in messages)
            if has_tool_result:
                answer = AIMessage(content="supervisor done")
            else:
                answer = AIMessage(
                    content="",
                    tool_calls=[{"id": "delegate-1", "name": "research", "args": {"task": "继续查证"}}],
                )
        elif self.bound_names == ("web_search",):
            answer = AIMessage(
                content="",
                tool_calls=[{"id": f"search-{len(messages)}", "name": "web_search", "args": {"query": "more"}}],
            )
        else:
            raise AssertionError(f"unexpected tool scope: {self.bound_names}")
        return answer


def test_native_subagent_budget_exhaustion_degrades_to_tool_result() -> None:
    """子代理步数预算耗尽必须降级为 ok=false 工具结果，而不是炸掉父图对话流。

    2026-11-11 线上缺陷：research 子代理跑满 max_steps 后，护栏 RuntimeError
    沿父 ToolNode 冒泡，整条 chat stream 以「对话失败」终止。
    """
    executions = []
    stored_events = []

    class Store:
        async def append(self, event, *, context, thread_id):
            stored_events.append(event.name)

    registry = _registry(executions)
    specs = build_native_subagent_specs(
        [SubAgentDefinition("research", "Research facts", "Be precise", ["web_search"], concurrency_mode="read_only")],
        registry,
    )
    agent = create_native_agent(
        AgentDefinition(name="supervisor", tools=("research",), max_steps=5),
        model=LoopingChildModel(),
        tools=[],
        subagents=specs,
        checkpointer=InMemoryCheckpointStore(),
        revision="supervisor-v1",
    )
    signal = AbortSignal()
    signal.set_deadline(30)
    result = asyncio.run(
        agent.run(
            [{"role": "user", "content": "核验版本"}],
            context=AgentExecutionContext(
                workspace_id="w1",
                conversation_id="c-budget",
                actor_user_id="u1",
                session=object(),
                event_store=Store(),
                abort_signal=signal,
            ),
        )
    )

    # 父图正常收尾，而不是随子代理异常一起失败。
    assert result.status == "succeeded"
    assert result.content == "supervisor done"
    delegated = [message for message in result.state["messages"] if message.type == "tool"]
    payload = json.loads(delegated[-1].content)
    assert payload["ok"] is False
    assert payload["subagent"] == "research"
    # 预算耗尽按独立原因上报，并标记可续传——父代理据此决定继续而不是当成已闭合。
    assert payload["reason"] == "budget_exhausted"
    assert payload["needs_continuation"] is True
    # 子代理在熔断前确实执行了若干次工具调用（护栏只限制模型调用数）。
    assert 0 < len(executions) < 10


class DelegatingLoopModel(_FakeChatModel):
    """父级按参数委派一次；子代理永续循环，用工具执行次数观测生效预算。"""

    bound_names: tuple[str, ...] = ()
    delegate_max_steps: int | None = None

    @property
    def _llm_type(self):
        return "native-subagent-budget-test"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"bound_names": tuple(tool.name for tool in tools)})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.bound_names == ("research",):
            has_tool_result = any(message.type == "tool" for message in messages)
            if has_tool_result:
                answer = AIMessage(content="supervisor done")
            else:
                args: dict = {"task": "继续查证"}
                if self.delegate_max_steps is not None:
                    args["max_steps"] = self.delegate_max_steps
                answer = AIMessage(
                    content="",
                    tool_calls=[{"id": "delegate-1", "name": "research", "args": args}],
                )
        elif self.bound_names == ("web_search",):
            answer = AIMessage(
                content="",
                tool_calls=[{"id": f"search-{len(messages)}", "name": "web_search", "args": {"query": "more"}}],
            )
        else:
            raise AssertionError(f"unexpected tool scope: {self.bound_names}")
        return answer


@pytest.mark.parametrize(
    ("requested", "definition_max", "expected_model_calls"),
    [
        # ① 预测值在定义范围内 → 直接生效
        (3, 8, 3),
        # ② 预测值大于定义值 → 收紧为定义值（不能放宽）
        (50, 4, 4),
        # ③ 非法值钳位：0 → 1；999 → 钳 50 后再被定义值收紧
        (0, 6, 1),
        (999, 6, 6),
    ],
)
def test_native_delegation_max_steps_prediction_only_tightens_budget(
    requested: int,
    definition_max: int,
    expected_model_calls: int,
) -> None:
    """委派 max_steps 预测（v1 行为回归）：钳 1~50、非法回落默认、只能收紧。"""
    executions = []
    registry = _registry(executions)
    specs = build_native_subagent_specs(
        [
            SubAgentDefinition(
                "research",
                "Research facts",
                "Be precise",
                ["web_search"],
                concurrency_mode="read_only",
                max_steps=definition_max,
            )
        ],
        registry,
    )
    agent = create_native_agent(
        AgentDefinition(name="supervisor", tools=("research",), max_steps=12),
        model=DelegatingLoopModel(delegate_max_steps=requested),
        tools=[],
        subagents=specs,
        checkpointer=InMemoryCheckpointStore(),
        revision="supervisor-budget-v1",
    )
    signal = AbortSignal()
    signal.set_deadline(30)
    result = asyncio.run(
        agent.run(
            [{"role": "user", "content": "核验版本"}],
            context=AgentExecutionContext(
                workspace_id="w1",
                conversation_id=f"c-budget-{requested}",
                actor_user_id="u1",
                abort_signal=signal,
            ),
        )
    )

    assert result.status == "succeeded"
    delegated = [message for message in result.state["messages"] if message.type == "tool"]
    payload = json.loads(delegated[-1].content)
    # 子代理永续循环必然以预算耗尽收场；工具执行次数 = 生效的模型调用预算。
    assert payload["reason"] == "budget_exhausted"
    assert payload["needs_continuation"] is True
    assert len(executions) == expected_model_calls
