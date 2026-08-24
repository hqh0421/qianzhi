"""Harness 层统一 state 模型。"""

from __future__ import annotations

from typing import Any, Required, TypedDict


class QianzhiAgentState(TypedDict):
    """Harness 层 state 快照。

    当前为类型声明，不引入 LangGraph 的 reducer 机制。middleware 可在
    ``extra`` 中存放私有字段；子智能体边界默认会复制 state，但不继承
    父 agent 的完整对话历史。
    """

    messages: Required[list[dict[str, Any]]]
    """对话消息历史。"""

    step: int
    """当前步数。"""

    tools: list[Any]
    """当前可见工具列表（由 middleware / backend 动态计算）。"""

    extra: dict[str, Any]
    """middleware 私有状态。"""
