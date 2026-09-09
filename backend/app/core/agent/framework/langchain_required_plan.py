"""Deterministic Plan-and-Execute contract for Native LangChain agents."""

from __future__ import annotations

import json
from typing import Any, Literal, NotRequired, TypedDict

from langchain.agents.middleware import TodoListMiddleware
from langchain.agents.middleware.todo import PlanningState
from langchain.agents.middleware.types import ModelRequest, ModelResponse
from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.types import Command
from pydantic import BaseModel


class RequiredPlanTodo(TypedDict):
    content: str
    status: Literal["pending", "in_progress", "completed"]


class RequiredPlanInput(BaseModel):
    todos: list[RequiredPlanTodo]


class RequiredPlanState(PlanningState):
    qianzhi_plan_replans: NotRequired[int]
    qianzhi_plan_start_message_index: NotRequired[int]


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


def _error(tool_call_id: str, message: str) -> Command[Any]:
    return Command(
        update={
            "messages": [
                ToolMessage(
                    content=f"Plan contract error: {message}",
                    tool_call_id=tool_call_id,
                    name="write_todos",
                    status="error",
                )
            ]
        }
    )


def _run_messages(state: RequiredPlanState) -> list[Any]:
    messages = list(state.get("messages") or [])
    start = max(0, int(state.get("qianzhi_plan_start_message_index") or 0))
    return messages[start:]


def _has_current_plan(state: RequiredPlanState) -> bool:
    return any(
        isinstance(message, ToolMessage)
        and message.name == "write_todos"
        and getattr(message, "status", "success") != "error"
        for message in _run_messages(state)
    )


def _current_todos(state: RequiredPlanState) -> list[RequiredPlanTodo]:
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


def _write_required_todos(
    runtime: ToolRuntime[Any, RequiredPlanState], todos: list[RequiredPlanTodo]
) -> Command[Any]:
    state = runtime.state
    old_todos = _current_todos(state)
    shape_error = _validate_shape(todos, initial=not old_todos)
    if shape_error:
        return _error(runtime.tool_call_id, shape_error)

    old_by_content = {todo["content"]: todo for todo in old_todos}
    new_by_content = {todo["content"]: todo for todo in todos}
    if len(new_by_content) != len(todos):
        return _error(runtime.tool_call_id, "todo content must be unique")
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
            runtime.tool_call_id,
            "completed todos cannot be moved, removed, renamed, or reopened",
        )

    old_contents = [todo["content"] for todo in old_todos]
    new_contents = [todo["content"] for todo in todos]
    replans = int(state.get("qianzhi_plan_replans") or 0)
    if old_todos and old_contents != new_contents:
        replans += 1
        if replans > 1:
            return _error(runtime.tool_call_id, "the structural replan limit of one is exhausted")

    newly_completed = sum(
        todo["status"] == "completed"
        and old_by_content.get(todo["content"], {}).get("status") != "completed"
        for todo in todos
    )
    evidence_count = sum(
        _is_successful_execution_message(message)
        for message in _messages_since_last_plan(_run_messages(state))
    )
    if newly_completed > evidence_count:
        return _error(
            runtime.tool_call_id,
            "each completed todo requires successful execution evidence since the last plan update",
        )

    return Command(
        update={
            "todos": todos,
            "qianzhi_plan_replans": replans,
            "messages": [
                ToolMessage(
                    content=f"Updated required plan to {todos}",
                    tool_call_id=runtime.tool_call_id,
                    name="write_todos",
                )
            ],
        }
    )


async def _awrite_required_todos(
    runtime: ToolRuntime[Any, RequiredPlanState], todos: list[RequiredPlanTodo]
) -> Command[Any]:
    return _write_required_todos(runtime, todos)


class RequiredPlanMiddleware(TodoListMiddleware):
    """Make the upstream todo pattern a fail-closed execution contract."""

    state_schema = RequiredPlanState
    qianzhi_required_plan = True

    def __init__(self, *, max_replans: int = 1) -> None:
        if max_replans != 1:
            raise ValueError("Native required planning currently fixes max_replans at one")
        super().__init__(system_prompt=_SYSTEM_PROMPT)
        self.max_replans = max_replans
        self.binding_fingerprint = {"required_plan": 1, "max_replans": max_replans}
        self.tools = [
            StructuredTool.from_function(
                name="write_todos",
                description=self.tools[0].description,
                func=_write_required_todos,
                coroutine=_awrite_required_todos,
                args_schema=RequiredPlanInput,
                infer_schema=False,
            )
        ]

    async def awrap_model_call(self, request: ModelRequest, handler) -> ModelResponse | AIMessage:
        if not _has_current_plan(request.state):
            request = request.override(
                tools=[tool for tool in request.tools if tool.name == "write_todos"]
            )
        return await super().awrap_model_call(request, handler)

    def after_model(self, state: RequiredPlanState, runtime) -> dict[str, Any] | None:
        messages = _run_messages(state)
        last_ai = next((item for item in reversed(messages) if isinstance(item, AIMessage)), None)
        if last_ai is None:
            return None
        calls = list(last_ai.tool_calls or [])
        planning_calls = [call for call in calls if call["name"] == "write_todos"]
        if len(planning_calls) > 1 or (planning_calls and len(calls) > 1):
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
        if not all(todo["status"] == "completed" for todo in todos):
            raise RuntimeError("Plan-and-Execute cannot finish with incomplete todos")
        if not any(_is_successful_execution_message(message) for message in messages):
            raise RuntimeError("Plan-and-Execute cannot finish without execution evidence")
        return None

    async def aafter_model(self, state: RequiredPlanState, runtime) -> dict[str, Any] | None:
        return self.after_model(state, runtime)
