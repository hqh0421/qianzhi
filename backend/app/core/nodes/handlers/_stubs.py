"""Explicit unsupported or partially aligned node handlers.

These handlers must not pretend that external side effects have completed.
They fail clearly so workflow traces remain trustworthy in production.
"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import StaticMessageNodeHandler


class UnsupportedNodeHandler(StaticMessageNodeHandler):
    message = "节点暂未接入真实执行器。"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        message = f"{context.node['title']}: {self.message}"
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={"implemented": False, "nodeType": self.node_type},
            error=message,
        )

