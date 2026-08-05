"""模型 Provider 抽象层。

参考 Dify 的模型适配层设计，通过 Protocol 定义统一接口，
业务代码不直接依赖任何具体模型 SDK。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List, Optional, Protocol, runtime_checkable


def resolve_thinking_level(
    *,
    model_config: Any | None = None,
    request_thinking_level: str | None = None,
    default_level: str = "medium",
) -> str | None:
    """解析最终生效的 thinking level。

    优先级：
    1. 请求/节点级显式配置（非 off）
    2. 模型配置中心的 thinking_mode 开关
    3. 默认不启用
    """
    if request_thinking_level and request_thinking_level != "off":
        return request_thinking_level
    if model_config and getattr(model_config, "thinking_mode", False):
        return default_level
    return None


@dataclass
class ModelResponse:
    """模型调用统一响应。"""

    text: str
    input_tokens: int
    output_tokens: int
    cost_cents: Optional[int] = None
    tool_calls: Optional[List[Dict]] = None  # OpenAI function calling 格式
    finish_reason: Optional[str] = None


@runtime_checkable
class ModelProvider(Protocol):
    """模型 Provider 协议：所有 Provider 必须实现此接口。"""

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 12000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> ModelResponse:
        """调用模型 Chat Completion API。"""
        ...

    async def chat_completion_stream(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 12000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """流式调用模型，逐 token yield 文本片段。"""
        ...
