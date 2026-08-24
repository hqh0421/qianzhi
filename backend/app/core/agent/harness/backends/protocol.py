"""Backend 协议：隔离 Agent 与外部运行环境。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.core.agent.tools.registry import AgentToolDefinition


class BackendProtocol(ABC):
    """Agent Harness backend 协议。

    backend 负责把外部系统（mock-server、工作区资源、文件系统、沙箱）
    暴露为 agent 可调用的工具集合，并在需要时提供复位能力。
    """

    @abstractmethod
    def list_tools(self) -> list[AgentToolDefinition]:
        """返回本 backend 提供的工具列表。"""
        ...

    @abstractmethod
    async def execute_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """执行一个工具调用，返回可被 runtime 回灌的结果字典。"""
        ...

    def reset(self) -> None:
        """复位 backend 状态（演示场景用）。默认空实现。"""
        return None
