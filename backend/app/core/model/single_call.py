"""model 层单次调用：一次 chat_completion 拿文本/用量/工具调用，不起 agent 循环。

自 `app.core.agent.subagent._call_subagent_model` 解耦而来（Legacy 退役评估
Phase 1，B 类）：验收判定（acceptance）与 RSI 盲评（harness_judge）只需要
"调一次模型拿结论"，挂在 agent 运行时模块下纯属历史原因。subagent 侧的
`_call_subagent_model` 现为别名转发，供 Legacy 循环与既有测试的 monkeypatch
目标使用，随 Legacy 退役一并移除。
"""

from __future__ import annotations

from typing import Any

from app.core.model.openai_provider import create_provider
from app.core.model.provider import resolve_thinking_level


async def call_model_once(
    messages: list[dict],
    model_name: str,
    model_config: Any,
    tools: list[dict] | None = None,
) -> tuple[str, dict[str, int], list[dict] | None, str | None]:
    """调用模型，返回 (content, tokens, tool_calls, finish_reason)。"""
    thinking_level = resolve_thinking_level(model_config=model_config)
    if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        response = await provider.chat_completion(
            model=model_name,
            messages=messages,
            temperature=model_config.temperature,
            max_tokens=model_config.max_tokens,
            tools=tools,
            thinking_level=thinking_level,
        )
        return (
            response.text,
            {
                "prompt": response.input_tokens,
                "completion": response.output_tokens,
                "total": response.input_tokens + response.output_tokens,
            },
            response.tool_calls,
            response.finish_reason,
        )

    provider = create_provider("mock", "local://mock", "")
    response = await provider.chat_completion(
        model=model_name,
        messages=messages,
        thinking_level=thinking_level,
    )
    return (
        response.text,
        {
            "prompt": response.input_tokens,
            "completion": response.output_tokens,
            "total": response.input_tokens + response.output_tokens,
        },
        response.tool_calls,
        response.finish_reason,
    )
