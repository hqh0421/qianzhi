"""provider 流式事件增强（19/FR-6）：在既有文本流之上回传结构化事件。

既有 ``chat_completion_stream`` 只 yield 文本片段（丢 tool_calls delta），native
收尾轮之外无法使用流式。本模块提供 ``chat_completion_stream_events``：同一流式
请求，但 yield 结构化事件——

* ``{"type": "text_delta", "text": str}``        正文增量（delta.content，不含 reasoning）
* ``{"type": "reasoning_delta", "text": str}``   思考增量（delta.reasoning_content，推理模型才有）
* ``{"type": "finish", "finish_reason": str, "tool_calls": [{id,name,arguments}...], "usage": dict|None}``

tool_calls 分片按 OpenAI 流式协议聚合（delta.tool_calls[].index + arguments
增量拼接）。实现为纯函数包装：消费既有文本流会丢 tool_calls，因此 events 版
在 OpenAIProvider 上以独立方法实现（复用同一 payload 构造与重试口径），zhipu
等 OpenAI 兼容端点直接可用；Anthropic/自定义 full_url 端点未覆盖（这些
provider 的模型走非流式降级）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, AsyncIterator

if TYPE_CHECKING:
    from app.core.model.openai_provider import OpenAICompatibleProvider


def _aggregate_tool_call_deltas(delta_tool_calls: list[dict], accumulator: dict[int, dict]) -> None:
    """按 OpenAI 流式分片协议聚合 tool_calls：首片带 id/name，后续片增量拼 arguments。"""
    for piece in delta_tool_calls or []:
        index = int(piece.get("index") or 0)
        slot = accumulator.setdefault(index, {"id": "", "name": "", "arguments": ""})
        if piece.get("id"):
            slot["id"] = piece["id"]
        function = piece.get("function") or {}
        if function.get("name"):
            slot["name"] = function["name"]
        if function.get("arguments"):
            slot["arguments"] += function["arguments"]


def _extract_text(*values) -> str:
    """与 OpenAIProvider._extract_text_content 同口径的文本提取（str/list 兼容）。"""
    for value in values:
        if isinstance(value, str) and value:
            return value
        if isinstance(value, list):
            parts = []
            for block in value:
                if isinstance(block, dict) and block.get("text"):
                    parts.append(str(block["text"]))
                elif isinstance(block, str):
                    parts.append(block)
            if parts:
                return "".join(parts)
    return ""


async def chat_completion_stream_events(
    provider: "OpenAICompatibleProvider",
    *,
    model: str,
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    tools: list[dict] | None = None,
    thinking_level: str | None = None,
) -> AsyncIterator[dict]:
    """流式结构化事件。只覆盖 OpenAI 兼容 client 分支（zhipu/xiaomi/deepseek 等）。

    full_url 与 Anthropic 形态的 provider 未实现 events——调用方（模型适配层）
    应探测 ``provider.chat_completion_stream_events`` 属性，缺失时降级非流式。
    """
    from app.core.model.openai_provider import RETRYABLE_STATUS_CODES, _parse_retry_after_ms

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
        "stream": True,
    }
    if thinking_level:
        payload["reasoning_effort"] = "medium"
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    attempt = 0
    max_attempts = 2
    while True:
        tool_accumulator: dict[int, dict] = {}
        finish_reason = ""
        usage = None
        try:
            stream = await provider.client.chat.completions.create(**payload)
            async for chunk in stream:
                if getattr(chunk, "usage", None) is not None:
                    usage_obj = chunk.usage
                    usage = {
                        "input_tokens": getattr(usage_obj, "prompt_tokens", None),
                        "output_tokens": getattr(usage_obj, "completion_tokens", None),
                    }
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                # reasoning 与正文是两个通道：合并进同一 text_delta 会把模型思考
                # 原话流进回复正文（历史缺陷），拆开后由 harness 分别路由。
                reasoning = _extract_text(getattr(delta, "reasoning_content", None))
                if reasoning:
                    yield {"type": "reasoning_delta", "text": reasoning}
                content_text = _extract_text(getattr(delta, "content", None))
                if content_text:
                    yield {"type": "text_delta", "text": content_text}
                raw_calls = getattr(delta, "tool_calls", None)
                if raw_calls:
                    _aggregate_tool_call_deltas(
                        [call.model_dump() if hasattr(call, "model_dump") else dict(call) for call in raw_calls],
                        tool_accumulator,
                    )
                choice_finish = getattr(chunk.choices[0], "finish_reason", None)
                if choice_finish:
                    finish_reason = str(choice_finish)
            break
        except Exception as exc:
            retryable = (
                isinstance(exc, (TimeoutError, ConnectionError))
                or "timeout" in str(exc).lower()
                or getattr(exc, "status_code", None) in RETRYABLE_STATUS_CODES
            )
            if not retryable or attempt + 1 >= max_attempts:
                raise
            attempt += 1
            import asyncio

            await asyncio.sleep(min(2 * attempt, 5))

    tool_calls = [
        {
            "id": slot["id"] or f"stream-{index}",
            "name": slot["name"],
            "arguments": slot["arguments"],
        }
        for index, slot in sorted(tool_accumulator.items())
    ]
    yield {
        "type": "finish",
        "finish_reason": finish_reason or ("tool_calls" if tool_calls else "stop"),
        "tool_calls": tool_calls,
        "usage": usage,
        "_retry_after_ms": _parse_retry_after_ms(None),
    }



