"""内核消息类型。

命名上刻意保留 ``AIMessage`` 等通用词——它们是行业通行概念，不属于上游私有
API。序列化不在这里，见 ``engine/wire.py``：报文格式是我们自己实现的，不再
调用上游的 ``convert_to_openai_*``。

消息类型本身暂时仍沿用上游实现，这是**有意的顺序**：``create_agent`` 与中间件
的接口就是这些类型，在 Phase 3 自研执行循环之前换掉它们等于同时改接口和实现，
无法定位问题。等循环归我们之后（Phase 3），这层再做替换。
"""

from __future__ import annotations

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from app.core.agent.engine.wire import messages_to_openai as to_openai_messages
from app.core.agent.engine.wire import tool_to_openai as to_openai_tool

__all__ = [
    "AIMessage",
    "AIMessageChunk",
    "BaseMessage",
    "HumanMessage",
    "SystemMessage",
    "ToolMessage",
    "to_openai_messages",
    "to_openai_tool",
]
