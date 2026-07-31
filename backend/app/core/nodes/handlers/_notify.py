"""Notify 通知节点处理器（备用基类）。"""

from __future__ import annotations

from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class NotifyNodeHandler(BaseNodeHandler):
    """通知基类（备用）。"""

    node_type = "notify"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        message = f"{context.node['title']}: 通知节点暂未接入。"
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={"sent": False, "channel": self.node_type},
            error=message,
        )

