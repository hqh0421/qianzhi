"""工具调用后处理 middleware（V1 占位）。"""

from __future__ import annotations

from typing import Any

from app.core.agent.harness.middleware.base import AgentMiddleware


class PatchToolCallsMiddleware(AgentMiddleware):
    """修正/增强工具调用结果，当前为占位实现。"""

    name = "patch_tool_calls"

    async def on_tool_execution(
        self,
        context: dict[str, Any],
        tool_call: dict[str, Any],
        result: dict[str, Any],
    ) -> dict[str, Any]:
        return result
