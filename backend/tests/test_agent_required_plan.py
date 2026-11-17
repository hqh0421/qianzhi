import asyncio
from typing import ClassVar

import pytest
from pydantic import BaseModel

from app.core.agent.engine import AIMessage, HumanMessage, InMemoryCheckpointStore, ToolMessage
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.required_plan import RequiredPlanMiddleware
from app.core.agent.harness import create_native_agent
from app.core.agent.native_response import map_native_run_response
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


class EmptyInput(BaseModel):
    pass


def _context(conversation_id: str = "c1") -> AgentExecutionContext:
    return AgentExecutionContext(
        workspace_id="w1",
        conversation_id=conversation_id,
        actor_user_id="u1",
    )


def _execution_tool(
    executions: list[str], *, ok: bool = True, requires_approval: bool = False
) -> AgentToolDefinition:
    async def execute(_payload, _session):
        executions.append("work")
        return AgentToolExecutionResult(ok=ok, summary="work completed" if ok else "work failed")

    return AgentToolDefinition(
        name="do_work",
        title="Do work",
        description="Produce execution evidence",
        category="test",
        input_model=EmptyInput,
        executor=execute,
        defer_loading=False,
        requires_approval=requires_approval,
    )


class CompletingPlanModel(_FakeChatModel):
    bound_names: tuple[str, ...] = ()
    observed: ClassVar[list[tuple[str, ...]]] = []

    @property
    def _llm_type(self):
        return "required-plan-completing-test"

    def bind_tools(self, tools, **kwargs):
        names = tuple(tool.name for tool in tools)
        self.observed.append(names)
        return self.model_copy(update={"bound_names": names})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last_user = max(
            (index for index, message in enumerate(messages) if isinstance(message, HumanMessage)),
            default=-1,
        )
        tool_names = [
            message.name
            for message in messages[last_user + 1 :]
            if isinstance(message, ToolMessage)
        ]
        if not tool_names:
            # 收尾否决门的修正注解（PLAN-GATE，HumanMessage）会把 last_user 切片
            # 前移到修正处——此时本轮已有计划历史，桩按「收尾」响应，让第二次
            # premature 走 fail-closed（19/FR-1 语义：第一次修正、第二次拒绝）。
            if any("PLAN-GATE" in str(getattr(m, "content", "")) for m in messages):
                return AIMessage(content="修正后仍宣称完成")
            assert self.bound_names == ("write_todos",)
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "plan-1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "执行工作", "status": "in_progress"}]},
                    }
                ],
            )
        elif tool_names == ["write_todos"]:
            assert set(self.bound_names) == {"do_work", "write_todos"}
            message = AIMessage(
                content="", tool_calls=[{"id": "work-1", "name": "do_work", "args": {}}]
            )
        elif tool_names == ["write_todos", "do_work"]:
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "plan-2",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "执行工作", "status": "completed"}]},
                    }
                ],
            )
        else:
            message = AIMessage(content="verified result")
        return message


class IncompletePlanModel(CompletingPlanModel):
    @property
    def _llm_type(self):
        return "required-plan-incomplete-test"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if not any(isinstance(message, ToolMessage) for message in messages):
            return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
        return AIMessage(content="premature")


class NoPlanModel(CompletingPlanModel):
    @property
    def _llm_type(self):
        return "required-plan-missing-test"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        assert self.bound_names == ("write_todos",)
        return AIMessage(content="skipped plan")


class ReplanningModel(CompletingPlanModel):
    @property
    def _llm_type(self):
        return "required-plan-replanning-test"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last_user = max(
            (index for index, message in enumerate(messages) if isinstance(message, HumanMessage)),
            default=-1,
        )
        results = [
            message
            for message in messages[last_user + 1 :]
            if isinstance(message, ToolMessage)
        ]
        if not results:
            call = {
                "id": "plan-a",
                "name": "write_todos",
                "args": {"todos": [{"content": "方案 A", "status": "in_progress"}]},
            }
        elif [item.name for item in results] == ["write_todos"]:
            call = {"id": "work-a", "name": "do_work", "args": {}}
        elif [item.name for item in results] == ["write_todos", "do_work"]:
            call = {
                "id": "plan-b",
                "name": "write_todos",
                "args": {"todos": [{"content": "方案 B", "status": "in_progress"}]},
            }
        elif [item.name for item in results] == ["write_todos", "do_work", "write_todos"]:
            call = {"id": "work-b", "name": "do_work", "args": {}}
        elif len(results) == 4:
            call = {
                "id": "plan-c",
                "name": "write_todos",
                "args": {"todos": [{"content": "方案 C", "status": "in_progress"}]},
            }
        elif getattr(results[-1], "status", "success") == "error":
            call = {
                "id": "plan-complete",
                "name": "write_todos",
                "args": {"todos": [{"content": "方案 B", "status": "completed"}]},
            }
        else:
            return AIMessage(content="bounded")
        return AIMessage(content="", tool_calls=[call])


class CompletedStepMutationModel(CompletingPlanModel):
    @property
    def _llm_type(self):
        return "required-plan-completed-step-test"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last_user = max(
            (index for index, message in enumerate(messages) if isinstance(message, HumanMessage)),
            default=-1,
        )
        results = [
            message
            for message in messages[last_user + 1 :]
            if isinstance(message, ToolMessage)
        ]
        names = [item.name for item in results]
        if not results:
            call = {
                "id": "plan-start",
                "name": "write_todos",
                "args": {
                    "todos": [
                        {"content": "步骤 A", "status": "in_progress"},
                        {"content": "步骤 B", "status": "pending"},
                    ]
                },
            }
        elif names == ["write_todos"]:
            call = {"id": "work-a", "name": "do_work", "args": {}}
        elif names == ["write_todos", "do_work"]:
            call = {
                "id": "complete-a",
                "name": "write_todos",
                "args": {
                    "todos": [
                        {"content": "步骤 A", "status": "completed"},
                        {"content": "步骤 B", "status": "in_progress"},
                    ]
                },
            }
        elif len(results) == 3:
            call = {
                "id": "move-a",
                "name": "write_todos",
                "args": {
                    "todos": [
                        {"content": "步骤 B", "status": "in_progress"},
                        {"content": "步骤 A", "status": "completed"},
                    ]
                },
            }
        elif getattr(results[-1], "status", "success") == "error" and len(results) == 4:
            call = {"id": "work-b", "name": "do_work", "args": {}}
        elif names[-1] == "do_work":
            call = {
                "id": "complete-b",
                "name": "write_todos",
                "args": {
                    "todos": [
                        {"content": "步骤 A", "status": "completed"},
                        {"content": "步骤 B", "status": "completed"},
                    ]
                },
            }
        else:
            return AIMessage(content="frozen")
        return AIMessage(content="", tool_calls=[call])


def _agent(
    model,
    saver=None,
    executions=None,
    *,
    execution_ok: bool = True,
    requires_approval: bool = False,
):
    executions = executions if executions is not None else []
    return create_native_agent(
        AgentDefinition(
            name="planner",
            tools=("write_todos", "do_work"),
            max_steps=8,
            execution_mode="plan_and_execute",
        ),
        model=model,
        tools=[
            _execution_tool(
                executions,
                ok=execution_ok,
                requires_approval=requires_approval,
            )
        ],
        middleware=(RequiredPlanMiddleware(),),
        checkpointer=saver or InMemoryCheckpointStore(),
        revision="required-plan-v1",
    )


def test_required_plan_hides_execution_until_plan_and_requires_verified_completion() -> None:
    executions: list[str] = []
    CompletingPlanModel.observed.clear()
    result = asyncio.run(
        _agent(CompletingPlanModel(), executions=executions).run(
            [{"role": "user", "content": "complete a complex task"}], context=_context()
        )
    )

    assert result.status == "succeeded"
    assert result.content == "verified result"
    assert result.state["todos"] == [{"content": "执行工作", "status": "completed"}]
    assert result.state["qianzhi_plan_replans"] == 0
    assert executions == ["work"]
    assert CompletingPlanModel.observed[0] == ("write_todos",)


@pytest.mark.parametrize(
    ("model", "message"),
    [
        (NoPlanModel(), "before creating a plan"),
        (IncompletePlanModel(), "incomplete todos"),
    ],
)
def test_required_plan_fails_closed_on_missing_or_incomplete_plan(model, message) -> None:
    with pytest.raises(RuntimeError, match=message):
        asyncio.run(
            _agent(model).run(
                [{"role": "user", "content": "complete a complex task"}], context=_context()
            )
        )


def test_failed_tool_result_cannot_be_used_as_completion_evidence() -> None:
    with pytest.raises(RuntimeError, match="incomplete todos"):
        asyncio.run(
            _agent(CompletingPlanModel(), execution_ok=False).run(
                [{"role": "user", "content": "complete a complex task"}], context=_context()
            )
        )


def test_plan_mode_requires_guard_and_guard_is_rejected_for_react() -> None:
    common = {
        "model": CompletingPlanModel(),
        "tools": [_execution_tool([])],
        "checkpointer": InMemoryCheckpointStore(),
        "revision": "required-plan-v1",
    }
    with pytest.raises(ValueError, match="requires exactly one"):
        create_native_agent(
            AgentDefinition(
                name="planner",
                tools=("do_work",),
                execution_mode="plan_and_execute",
            ),
            middleware=(),
            **common,
        )
    with pytest.raises(ValueError, match="only valid"):
        create_native_agent(
            AgentDefinition(name="planner", tools=("write_todos", "do_work")),
            middleware=(RequiredPlanMiddleware(),),
            **common,
        )


def test_new_user_turn_resets_completed_plan_state() -> None:
    saver = InMemoryCheckpointStore()
    executions: list[str] = []
    first = _agent(CompletingPlanModel(), saver=saver, executions=executions)
    first_result = asyncio.run(first.run([{"role": "user", "content": "first task"}], context=_context()))
    second = _agent(CompletingPlanModel(), saver=saver, executions=executions)
    # 平台契约：每次 run 由调用方传全量历史（见 native_runtime_service），循环
    # 自身每轮 fresh start。上一轮的已完成计划不得泄漏进本轮判定，
    # 靠 qianzhi_plan_start_message_index 把切片起点压到本轮第一条消息。
    result = asyncio.run(
        second.run(
            [*first_result.state["messages"], {"role": "user", "content": "second task"}],
            context=_context(),
        )
    )

    assert result.status == "succeeded"
    assert executions == ["work", "work"]
    assert result.state["qianzhi_plan_replans"] == 0


def test_required_plan_allows_only_one_structural_replan() -> None:
    executions: list[str] = []
    result = asyncio.run(
        _agent(ReplanningModel(), executions=executions).run(
            [{"role": "user", "content": "adapt once"}], context=_context()
        )
    )

    plan_messages = [
        message
        for message in result.state["messages"]
        if isinstance(message, ToolMessage) and message.name == "write_todos"
    ]
    assert result.status == "succeeded"
    assert result.content == "bounded"
    assert result.state["todos"] == [{"content": "方案 B", "status": "completed"}]
    assert result.state["qianzhi_plan_replans"] == 1
    assert executions == ["work", "work"]
    assert sum(message.status == "error" for message in plan_messages) == 1


def test_required_plan_survives_public_approval_resume() -> None:
    executions: list[str] = []
    runtime = _agent(
        CompletingPlanModel(),
        executions=executions,
        requires_approval=True,
    )
    context = _context()
    waiting = asyncio.run(
        runtime.run([{"role": "user", "content": "approved complex task"}], context=context)
    )
    public = map_native_run_response(waiting, model="test-model")

    assert waiting.status == "waiting_approval"
    assert waiting.state["todos"] == [{"content": "执行工作", "status": "in_progress"}]
    assert executions == []

    result = asyncio.run(
        runtime.resume_public(
            approval_id=public.structured["approvalId"],
            decision="approve",
            approval_keys=set(public.structured["approvalRequests"][0]["approvalKeys"]),
            context=context,
        )
    )
    assert result.status == "succeeded"
    assert result.state["todos"] == [{"content": "执行工作", "status": "completed"}]
    assert executions == ["work"]


def test_completed_plan_step_is_frozen_and_each_step_needs_fresh_evidence() -> None:
    executions: list[str] = []
    result = asyncio.run(
        _agent(CompletedStepMutationModel(), executions=executions).run(
            [{"role": "user", "content": "complete two steps"}], context=_context()
        )
    )

    errors = [
        message
        for message in result.state["messages"]
        if isinstance(message, ToolMessage)
        and message.name == "write_todos"
        and message.status == "error"
    ]
    assert result.status == "succeeded"
    assert result.content == "frozen"
    assert result.state["todos"] == [
        {"content": "步骤 A", "status": "completed"},
        {"content": "步骤 B", "status": "completed"},
    ]
    assert executions == ["work", "work"]
    assert len(errors) == 1


def test_resume_replay_injects_plan_completion_guidance() -> None:
    """19/FR-1：审批恢复重放的第一模型步注入完成引导（不依赖用户 prompt 措辞）。"""
    from app.core.agent.engine import SystemMessage
    from app.core.agent.framework.required_plan import _with_resume_guidance

    # 无既有 system 消息：直接给引导
    guidance = _with_resume_guidance(None)
    assert "Resume note" in guidance.content and "write_todos" in guidance.content
    # 有既有 system：追加而非替换（前缀缓存第一段字节不受影响）
    merged = _with_resume_guidance(SystemMessage(content="固定人设"))
    assert merged.content.startswith("固定人设")
    assert "Resume note" in merged.content




