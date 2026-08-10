"""Explicit human approval workflow node."""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class HumanApprovalNodeHandler(BaseNodeHandler):
    node_type = "human_approval"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        if not context.workflow_approval_granted:
            return NodeExecutionResult(
                status="failed",
                output="人工确认尚未批准。",
                error="人工确认节点只能在批准后继续执行。",
            )
        upstream = self.upstream(context)
        return NodeExecutionResult(
            output=upstream,
            inputs=context.inputs,
            outputs={"approved": True, "output": upstream},
        )
