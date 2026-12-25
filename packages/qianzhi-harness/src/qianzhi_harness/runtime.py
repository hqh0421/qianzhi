"""SDK high-level runtime helpers: OpenAI-compatible model adapter, budget guard, and loop factory."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

import httpx

from qianzhi_harness.engine import (
    AIMessage,
    AgentLoop,
    BaseMessage,
    ChatModelBase,
    HarnessHook,
    HumanMessage,
    LoopRequest,
    Middleware,
    ModelOutcome,
    build_agent_loop,
    to_openai_messages,
    to_openai_tool,
)
from qianzhi_harness.harness import (
    ContextMiddleware,
    PatchToolCallsMiddleware,
    SummarizationMiddleware,
    action_fingerprint,
    budget_exhausted_notice,
    classify_task,
    detect_stagnation,
    plan_step_budget,
    wrap_up_nudge,
)
from qianzhi_harness.harness.stack import build_harness_stack
from qianzhi_harness.profiles import ConstraintProfile, ToolBudgetCapMiddleware, resolve_profile

__all__ = [
    "BudgetGuardMiddleware",
    "OpenAICompatibleChatModel",
    "create_harness_loop",
]

_RETRYABLE_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504})


class OpenAICompatibleChatModel(ChatModelBase):
    """Async OpenAI-compatible chat model adapter (Ollama / ZhiShu LiteLLM / cloud APIs).

    Includes bounded retry/backoff for retryable HTTP/network failures and fast-fail for 400/401/403.
    """

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434/v1",
        model: str = "qwen2.5-coder:14b",
        api_key: str = "ollama",
        timeout: float = 60.0,
        max_retries: int = 2,
        temperature: float = 0.0,
        tools: Sequence[Any] = (),
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.temperature = temperature
        self._tools = tuple(tools)
        self._client = client

    def bind_tools(self, tools: Sequence[Any]) -> OpenAICompatibleChatModel:
        return OpenAICompatibleChatModel(
            base_url=self.base_url,
            model=self.model,
            api_key=self.api_key,
            timeout=self.timeout,
            max_retries=self.max_retries,
            temperature=self.temperature,
            tools=tuple(tools),
            client=self._client,
        )

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(messages),
            "temperature": self.temperature,
        }
        if self._tools:
            body["tools"] = [to_openai_tool(t) for t in self._tools]
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        url = f"{self.base_url}/chat/completions"

        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self.timeout)
        try:
            for attempt in range(self.max_retries + 1):
                try:
                    resp = await client.post(url, json=body, headers=headers)
                except (httpx.TimeoutException, httpx.ConnectError):
                    if attempt >= self.max_retries:
                        raise
                    await asyncio.sleep(0.25 * (2**attempt))
                    continue
                if resp.status_code in _RETRYABLE_STATUS and attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 0.25 * (2**attempt)
                    await asyncio.sleep(min(delay, 5.0))
                    continue
                resp.raise_for_status()
                data = resp.json()
                return self._parse_response(data)
            raise RuntimeError("Exhausted model retries")
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _parse_response(data: dict[str, Any]) -> AIMessage:
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        tool_calls: list[dict[str, Any]] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                args = {"_raw": raw_args}
            tool_calls.append({"id": tc.get("id") or "", "name": fn.get("name") or "", "args": args})
        usage_raw = data.get("usage")
        usage = (
            {
                "input_tokens": int(usage_raw.get("prompt_tokens") or 0),
                "output_tokens": int(usage_raw.get("completion_tokens") or 0),
                "total_tokens": int(usage_raw.get("total_tokens") or 0),
            }
            if isinstance(usage_raw, dict)
            else None
        )
        return AIMessage(content=str(msg.get("content") or ""), tool_calls=tool_calls, usage_metadata=usage)


class BudgetGuardMiddleware(Middleware):
    """Deterministic step budget + repeat/oscillation stagnation guard."""

    name = "budget_guard"
    harness_layer = "structure"

    def __init__(self, *, max_steps: int = 12, task_class: str | None = None) -> None:
        self.max_steps = max(1, int(max_steps))
        self.task_class = task_class

    async def awrap_model_call(
        self,
        request: LoopRequest,
        handler: Callable[[LoopRequest], Awaitable[Any]],
    ) -> Any:
        state = request.state
        used = int(state.get("qianzhi_model_calls") or 0)
        tclass = self.task_class or classify_task([getattr(t, "name", "") for t in request.tools])
        budget = plan_step_budget(task_class=tclass, max_steps=self.max_steps)
        progress = budget.at(used)

        # Collect fingerprints of recent assistant tool calls to detect loops
        fps: list[str] = []
        for m in request.messages:
            for tc in getattr(m, "tool_calls", None) or ():
                fps.append(action_fingerprint(str(tc.get("name") or ""), tc.get("args") or {}))
        stagnation = detect_stagnation(fps)

        if stagnation.action == "stop":
            return ModelOutcome(
                message=AIMessage(content=f"已触发停滞熔断：{stagnation.detail}。停止重复调用并交付当前已知结果。"),
                state={"qianzhi_model_calls": used + 1, "qianzhi_stopped_reason": "stagnation"},
            )
        if progress.exhausted:
            return ModelOutcome(
                message=AIMessage(content=budget_exhausted_notice(progress)),
                state={"qianzhi_model_calls": used + 1, "qianzhi_stopped_reason": "budget_exhausted"},
            )

        messages = list(request.messages)
        if stagnation.action == "nudge":
            messages.append(HumanMessage(content=f"检测到可能空转（{stagnation.detail}）。请更换参数、换工具或直接收尾。"))
        elif progress.should_wrap_up:
            messages.append(HumanMessage(content=wrap_up_nudge(progress)))

        result = await handler(request.override(messages=messages))
        msg = result.message if isinstance(result, ModelOutcome) else result
        extra = dict(result.state) if isinstance(result, ModelOutcome) else {}
        extra["qianzhi_model_calls"] = used + 1
        return ModelOutcome(message=msg, state=extra)


def create_harness_loop(
    *,
    model: ChatModelBase,
    tools: Sequence[Any] = (),
    system_prompt: str | None = None,
    checkpointer: Any,
    max_steps: int = 12,
    max_tool_chars: int = 8000,
    max_input_tokens: int = 24000,
    memory: str = "",
    skills: dict[str, str] | None = None,
    profile: ConstraintProfile = "balanced",
    soft_tool_errors: bool | None = None,
    extra_hooks: Sequence[HarnessHook] = (),
    extra_middleware: Sequence[Middleware] = (),
) -> AgentLoop:
    """Assemble the canonical 5-layer Qianzhi Harness stack and return an executable AgentLoop."""
    p = resolve_profile(profile)
    hooks: list[Any] = [
        PatchToolCallsMiddleware(),
        ContextMiddleware(memory=memory, skills=skills, max_tool_chars=max_tool_chars),
        SummarizationMiddleware(max_input_tokens=max_input_tokens),
        *extra_hooks,
    ]
    middleware: list[Any] = [BudgetGuardMiddleware(max_steps=max_steps)]
    if p.max_visible_tools is not None:
        middleware.append(ToolBudgetCapMiddleware(max_visible_tools=p.max_visible_tools))
    middleware.extend(extra_middleware)
    stack = build_harness_stack(hooks=hooks, middleware=middleware)
    return build_agent_loop(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        middleware=stack.middleware,
        hooks=stack.hooks,
        checkpointer=checkpointer,
        soft_tool_errors=p.soft_tool_errors if soft_tool_errors is None else soft_tool_errors,
    )
