"""Agent Harness middleware 协议。"""

from __future__ import annotations

from abc import ABC
from typing import Any

from app.core.agent.tools.registry import AgentToolDefinition


class AgentMiddleware(ABC):
    """Agent Harness middleware 基类。

    V1 阶段 middleware 主要在 ``create_agent`` 组装阶段贡献工具、子智能体
    和系统提示词；runtime 内部 hook 点完善后，再逐步接入 ``on_model_request``
    / ``on_tool_execution`` 等运行时回调。
    """

    name: str = ""

    # 可选：本 middleware 贡献的工具
    tools: list[AgentToolDefinition] | None = None

    # 可选：本 middleware 贡献的 state 字段
    state_schema: type | None = None

    async def before_agent(
        self,
        context: dict[str, Any],
        state: dict[str, Any],
    ) -> dict[str, Any]:
        """Agent 启动前调用。"""
        return state

    async def on_model_request(
        self,
        context: dict[str, Any],
        request: dict[str, Any],
    ) -> dict[str, Any]:
        """调用 LLM 前调用，可修改 tools / system_prompt / messages。"""
        return request

    async def on_model_response(
        self,
        context: dict[str, Any],
        response: dict[str, Any],
    ) -> dict[str, Any]:
        """LLM 返回后调用。"""
        return response

    async def on_tool_execution(
        self,
        context: dict[str, Any],
        tool_call: dict[str, Any],
        result: dict[str, Any],
    ) -> dict[str, Any]:
        """工具执行后调用，可修改结果或触发审批。"""
        return result

    async def after_agent(
        self,
        context: dict[str, Any],
        state: dict[str, Any],
        result: dict[str, Any],
    ) -> dict[str, Any]:
        """Agent 结束后调用。"""
        return result
