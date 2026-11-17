"""Deterministic Plan-and-Execute contract for native agents.

计划契约是「让模型先出计划再动手」这句话的可执行版本：它不是一个提示词，而是
一组**会被拒绝**的规则。三条不变量：

1. 动手之前必须先建计划（未建计划时模型只看得到 ``write_todos`` 一个工具）；
2. 勾掉一步必须有执行证据（上一次计划更新之后至少有一次成功的非计划类工具结果）；
3. 已完成的步骤不可移动、不可改名、不可重开，结构重排每次运行只有一次。

实现上依赖循环的三个入口：``awrap_model_call``（窄化工具 + 追加契约提示词）、
``after_model``（把违规的并行调用就地结掉）、工具本身（校验并写回 ``todos``）。
"""

from __future__ import annotations

import json
from typing import Any, Literal, TypedDict

from pydantic import BaseModel

from app.core.agent.engine import (
    AIMessage,
    HostTool,
    HumanMessage,
    LoopRequest,
    Middleware,
    StateUpdate,
    SystemMessage,
    ToolMessage,
    ToolScope,
)


class RequiredPlanTodo(TypedDict):
    content: str
    status: Literal["pending", "in_progress", "completed"]


class RequiredPlanInput(BaseModel):
    todos: list[RequiredPlanTodo]


_SYSTEM_PROMPT = """## Required Plan-and-Execute contract

This run is in Plan-and-Execute mode. Before using any execution tool, call
`write_todos` once with 1-8 concrete steps: exactly one step must be
`in_progress`, the rest `pending`, and none may already be `completed`.

After execution evidence satisfies a step, update the plan immediately. Do not
mark work completed without a successful non-planning tool result since the last
plan update. Completed steps are immutable. You may structurally revise only
unfinished steps, and at most once per run. Never call `write_todos` in parallel
with another tool. A final answer is allowed only after every todo is completed.
"""

_TOOL_DESCRIPTION = (
    "Create or update the required plan. Call exactly once before executing, then update it as steps complete."
)


def _error(tool_call_id: str, message: str) -> StateUpdate:
    return StateUpdate(
        messages=(
            ToolMessage(
                content=f"Plan contract error: {message}",
                tool_call_id=tool_call_id,
                name="write_todos",
                status="error",
            ),
        )
    )


def _run_messages(state) -> list[Any]:
    messages = list(state.get("messages") or [])
    start = max(0, int(state.get("qianzhi_plan_start_message_index") or 0))
    return messages[start:]


def _has_current_plan(state) -> bool:
    return any(
        isinstance(message, ToolMessage)
        and message.name == "write_todos"
        and getattr(message, "status", "success") != "error"
        for message in _run_messages(state)
    )


def _current_todos(state) -> list[RequiredPlanTodo]:
    return list(state.get("todos") or []) if _has_current_plan(state) else []


def _messages_since_last_plan(messages: list[Any]) -> list[Any]:
    last_plan_update = -1
    for index, message in enumerate(messages):
        if (
            isinstance(message, ToolMessage)
            and message.name == "write_todos"
            and getattr(message, "status", "success") != "error"
        ):
            last_plan_update = index
    return messages[last_plan_update + 1 :]


def _is_successful_execution_message(message: Any) -> bool:
    if (
        not isinstance(message, ToolMessage)
        or message.name == "write_todos"
        or getattr(message, "status", "success") == "error"
    ):
        return False
    content = message.content
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except (TypeError, ValueError):
            return True
    return not (isinstance(content, dict) and content.get("ok") is False)


def _validate_shape(todos: list[RequiredPlanTodo], *, initial: bool) -> str | None:
    if not 1 <= len(todos) <= 8:
        return "the plan must contain between 1 and 8 todos"
    if any(not str(todo.get("content") or "").strip() for todo in todos):
        return "every todo must have non-empty content"
    in_progress = sum(todo["status"] == "in_progress" for todo in todos)
    all_completed = all(todo["status"] == "completed" for todo in todos)
    if initial and any(todo["status"] == "completed" for todo in todos):
        return "the initial plan cannot contain completed todos"
    if not all_completed and in_progress != 1:
        return "an unfinished plan must have exactly one in_progress todo"
    if all_completed and in_progress:
        return "a completed plan cannot contain an in_progress todo"
    return None


def _write_required_todos(scope: ToolScope, todos: list[RequiredPlanTodo]) -> StateUpdate:
    state = scope.state
    old_todos = _current_todos(state)
    shape_error = _validate_shape(todos, initial=not old_todos)
    if shape_error:
        return _error(scope.tool_call_id, shape_error)

    old_by_content = {todo["content"]: todo for todo in old_todos}
    new_by_content = {todo["content"]: todo for todo in todos}
    if len(new_by_content) != len(todos):
        return _error(scope.tool_call_id, "todo content must be unique")
    if any(
        old_todo.get("status") == "completed"
        and (
            index >= len(todos)
            or todos[index]["content"] != old_todo["content"]
            or todos[index]["status"] != "completed"
        )
        for index, old_todo in enumerate(old_todos)
    ):
        return _error(
            scope.tool_call_id,
            "completed todos cannot be moved, removed, renamed, or reopened",
        )

    old_contents = [todo["content"] for todo in old_todos]
    new_contents = [todo["content"] for todo in todos]
    replans = int(state.get("qianzhi_plan_replans") or 0)
    if old_todos and old_contents != new_contents:
        replans += 1
        if replans > 1:
            return _error(scope.tool_call_id, "the structural replan limit of one is exhausted")

    newly_completed = sum(
        todo["status"] == "completed" and old_by_content.get(todo["content"], {}).get("status") != "completed"
        for todo in todos
    )
    evidence_count = sum(
        _is_successful_execution_message(message) for message in _messages_since_last_plan(_run_messages(state))
    )
    if newly_completed > evidence_count:
        return _error(
            scope.tool_call_id,
            "each completed todo requires successful execution evidence since the last plan update",
        )

    return StateUpdate(
        messages=(
            ToolMessage(
                content=f"Updated required plan to {todos}",
                tool_call_id=scope.tool_call_id,
                name="write_todos",
            ),
        ),
        state={"todos": todos, "qianzhi_plan_replans": replans},
    )


async def _awrite_required_todos(arguments: dict[str, Any], scope: ToolScope) -> StateUpdate:
    """工具入口：先按 schema 校验入参，再交给纯函数判定。"""
    parsed = RequiredPlanInput.model_validate(arguments)
    return _write_required_todos(scope, parsed.todos)


class RequiredPlanMiddleware(Middleware):
    """Make the upstream todo pattern a fail-closed execution contract."""

    name = "required_plan"
    qianzhi_required_plan = True
    #: Harness 装配层（见 ``harness.stack.LAYER_ORDER``）。计划模式限制模型可调用
    #: 的工具集，与延迟加载同属结构层。
    harness_layer = "structure"

    def __init__(self, *, max_replans: int = 1) -> None:
        if max_replans != 1:
            raise ValueError("Native required planning currently fixes max_replans at one")
        self.max_replans = max_replans
        self.binding_fingerprint = {"required_plan": 1, "max_replans": max_replans}
        self.tools = (
            HostTool(
                name="write_todos",
                description=_TOOL_DESCRIPTION,
                args_schema=RequiredPlanInput,
                coroutine=_awrite_required_todos,
            ),
        )

    async def awrap_model_call(self, request: LoopRequest, handler):
        if not _has_current_plan(request.state):
            # 未建计划前，模型只应看到 write_todos。这不是建议，是硬性收窄：
            # 把执行工具藏起来，比事后拒绝一次越权调用更省一轮 token。
            visible = [tool for tool in request.tools if getattr(tool, "name", "") == "write_todos"]
            request = request.override(tools=visible)
        if request.state.get("qianzhi_resume_replay"):
            # 19/FR-1：审批恢复后的第一个模型步注入完成引导——弱模型（实测
            # GLM-4-flash）恢复后倾向直接收尾，撞契约的 incomplete todos 拒绝。
            # 引导是 harness 职责，不依赖用户恢复消息的措辞。
            request = request.override(system_message=_with_resume_guidance(request.system_message))
        return await handler(request.override(system_message=_with_contract(request.system_message)))

    def after_model(self, state, runtime=None) -> dict[str, Any] | None:
        messages = _run_messages(state)
        last_ai = next((item for item in reversed(messages) if isinstance(item, AIMessage)), None)
        if last_ai is None:
            return None
        calls = list(last_ai.tool_calls or [])
        planning_calls = [call for call in calls if call["name"] == "write_todos"]
        if len(planning_calls) > 1 or (planning_calls and len(calls) > 1):
            # 并行调用写计划会产生「哪个计划生效」的歧义，所以整轮结掉。
            return {
                "messages": [
                    ToolMessage(
                        content="Plan contract error: write_todos must be the only tool call in its model turn",
                        tool_call_id=call["id"],
                        name=call["name"],
                        status="error",
                    )
                    for call in calls
                ]
            }
        todos = _current_todos(state)
        if calls:
            if not todos and not planning_calls:
                raise RuntimeError("Plan-and-Execute attempted execution before creating a plan")
            return None
        if not todos:
            raise RuntimeError("Plan-and-Execute cannot finish before creating a plan")
        # 收尾判定（incomplete / 无证据）移交收尾否决门（finish_gate，19/FR-1）：
        # 第一次提前收尾得到修正重试，第二次 fail-closed——主消息口径不变。
        return None

    def finish_gate(self, state) -> dict[str, Any] | None:
        """收尾否决门（19/FR-1）：第一次提前收尾注入修正，第二次 fail-closed。

        消息优先级与原契约一致：incomplete todos 先于无证据。修正消息用
        HumanMessage——历史尾部为 AI 文本时 ToolMessage 无前置 tool_call 会被
        OpenAI 兼容 API 拒；user 角色合法且语义等价（harness 侧修正指令）。
        """
        messages = _run_messages(state)
        todos = _current_todos(state)
        if not todos:
            return None  # 无计划收尾由 after_model 直接拒绝
        if all(todo["status"] == "completed" for todo in todos):
            if not any(_is_successful_execution_message(message) for message in messages):
                raise RuntimeError("Plan-and-Execute cannot finish without execution evidence")
            return None
        if state.get("qianzhi_plan_finish_refusals"):
            raise RuntimeError("Plan-and-Execute cannot finish with incomplete todos")
        return _corrective_update(state)


_RESUME_GUIDANCE = (
    "Resume note: an approval was granted and the suspended tool is being replayed. "
    "Continue executing the current plan from its unfinished steps. After each completed "
    "step, call `write_todos` to update statuses, and only give the final answer once "
    "every todo is completed."
)


def _with_resume_guidance(system_message):
    """把恢复完成引导追加到契约提示词之后（恢复重放第一步专用）。"""
    existing = getattr(system_message, "content", None)
    if isinstance(existing, str) and existing:
        return SystemMessage(content=f"{existing}\n\n{_RESUME_GUIDANCE}")
    return SystemMessage(content=_RESUME_GUIDANCE)


_GATE_NOTE = (
    "PLAN-GATE: the task is NOT finished — the plan still has unfinished steps. "
    "Continue executing the remaining steps now; call `write_todos` to update statuses "
    "after each completed step, and give the final answer only when every todo is completed."
)


def _corrective_update(state) -> dict[str, Any]:
    """收尾否决的修正载荷：PLAN-GATE 注解（HumanMessage，provider 合法）+ 拒绝计数。"""
    return {
        "messages": (HumanMessage(content=_GATE_NOTE),),
        "qianzhi_plan_finish_refusals": int(state.get("qianzhi_plan_finish_refusals") or 0) + 1,
    }


def _with_contract(system_message):
    """把契约提示词追加到 system 消息末尾。

    追加而不是替换：``definition.system_prompt`` 仍然独占开头，前缀缓存的
    「第一段字节」不受计划模式影响。
    """
    existing = getattr(system_message, "content", None)
    if isinstance(existing, str) and existing:
        return SystemMessage(content=f"{existing}\n\n{_SYSTEM_PROMPT}")
    if existing is not None and not isinstance(existing, str):
        blocks = [*existing, {"type": "text", "text": f"\n\n{_SYSTEM_PROMPT}"}]
        return SystemMessage(content=blocks)
    return SystemMessage(content=_SYSTEM_PROMPT)
