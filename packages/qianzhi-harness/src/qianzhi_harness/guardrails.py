"""Input and tool guardrail tripwires for AgentLoop."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from qianzhi_harness.engine import AIMessage, BaseMessage, LoopRequest, Middleware, ToolMessage

__all__ = [
    "GuardrailMiddleware",
    "GuardrailVerdict",
    "TripwireTriggered",
]


class TripwireTriggered(RuntimeError):
    """Raised when an input or tool guardrail vetoes execution in fail_mode='raise'."""

    def __init__(self, guardrail_name: str, reason: str) -> None:
        super().__init__(f"Guardrail tripwire {guardrail_name!r} triggered: {reason}")
        self.guardrail_name = guardrail_name
        self.reason = reason


@dataclass(frozen=True)
class GuardrailVerdict:
    """Result returned by a guardrail check."""

    allow: bool = True
    reason: str = ""


InputGuardrail = Callable[[Sequence[BaseMessage]], GuardrailVerdict | Awaitable[GuardrailVerdict]]
ToolGuardrail = Callable[[str, dict[str, Any]], GuardrailVerdict | Awaitable[GuardrailVerdict]]


class GuardrailMiddleware(Middleware):
    """Run input guardrails before model calls and tool guardrails before tool execution."""

    name = "guardrail_tripwire"
    harness_layer = "structure"

    def __init__(
        self,
        *,
        input_guardrails: Sequence[InputGuardrail] = (),
        tool_guardrails: Sequence[ToolGuardrail] = (),
        fail_mode: Literal["raise", "abort_message"] = "raise",
    ) -> None:
        self.input_guardrails = tuple(input_guardrails)
        self.tool_guardrails = tuple(tool_guardrails)
        self.fail_mode = fail_mode

    async def awrap_model_call(
        self,
        request: LoopRequest,
        handler: Callable[[LoopRequest], Awaitable[Any]],
    ) -> Any:
        for check in self.input_guardrails:
            verdict = check(request.messages)
            if inspect.isawaitable(verdict):
                verdict = await verdict
            if not verdict.allow:
                name = getattr(check, "__name__", "input_guardrail")
                raise TripwireTriggered(name, verdict.reason or "blocked by input guardrail")
        return await handler(request)

    def after_model(self, state: dict[str, Any], runtime: Any = None) -> dict[str, Any] | None:
        if not self.tool_guardrails:
            return None
        messages = list(state.get("messages") or [])
        last_ai = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
        if last_ai is None or not last_ai.tool_calls:
            return None

        blocked: list[ToolMessage] = []
        for call in last_ai.tool_calls:
            tool_name = str(call.get("name") or "")
            tool_args = call.get("args") if isinstance(call.get("args"), dict) else {}
            call_id = str(call.get("id") or "")
            for check in self.tool_guardrails:
                verdict = check(tool_name, tool_args)
                if inspect.isawaitable(verdict):
                    raise TypeError(
                        "Async tool_guardrails are not supported in synchronous after_model; "
                        "pass a synchronous callable."
                    )
                if not verdict.allow:
                    reason = verdict.reason or "blocked by tool guardrail"
                    name = getattr(check, "__name__", "tool_guardrail")
                    if self.fail_mode == "raise":
                        raise TripwireTriggered(name, reason)
                    blocked.append(
                        ToolMessage(
                            content=f"Tool call {tool_name!r} blocked by guardrail {name!r}: {reason}",
                            tool_call_id=call_id,
                            name=tool_name or "unknown",
                            status="error",
                        )
                    )
                    break

        if not blocked:
            return None
        # Replace tool_calls on the last AI message so _route() does not dispatch _tools_step.
        sanitized_ai = AIMessage(
            content=last_ai.content,
            tool_calls=[],
            id=last_ai.id,
            usage_metadata=last_ai.usage_metadata,
        )
        return {"messages": [sanitized_ai, *blocked]}
