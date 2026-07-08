"""模型 Provider 抽象层。

参考 Dify 的模型适配层设计，通过 Protocol 定义统一接口，
业务代码不直接依赖任何具体模型 SDK。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List, Optional, Protocol, runtime_checkable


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
        max_tokens: int = 80000,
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
        max_tokens: int = 80000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """流式调用模型，逐 token yield 文本片段。"""
        ...
