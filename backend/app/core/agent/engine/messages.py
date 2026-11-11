"""消息与工具 schema 序列化（Phase 1 自研）。

命名上刻意保留 ``AIMessage`` 等通用词——它们是行业通行概念，不属于上游私有
API；真正要摆脱的是 ``convert_to_openai_messages`` 这类「按上游消息对象形状做
分支」的转换器，Phase 1 会换成基于我们自己消息模型的直出序列化。
"""

from __future__ import annotations

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    SystemMessage,
    ToolMessage,
    convert_to_openai_messages,
)
from langchain_core.utils.function_calling import convert_to_openai_tool

__all__ = [
    "AIMessage",
    "AIMessageChunk",
    "BaseMessage",
    "SystemMessage",
    "ToolMessage",
    "to_openai_messages",
    "to_openai_tool",
]


def to_openai_messages(messages: list[BaseMessage]) -> list[dict]:
    """把会话消息序列化成 provider 请求体里的 ``messages`` 数组。"""
    converted = convert_to_openai_messages(messages)
    return list(converted) if isinstance(converted, list) else [converted]


def to_openai_tool(tool) -> dict:
    """把宿主工具序列化成 provider 请求体里的 ``tools[].function`` 定义。"""
    return convert_to_openai_tool(tool)
