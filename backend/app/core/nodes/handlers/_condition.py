"""Condition 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import evaluate_condition


class ConditionNodeHandler(BaseNodeHandler):
    node_type = "condition"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        matched = evaluate_condition(self.resolved_config(context), context.user_input, context.step_outputs, context.variables)
        branch = "true" if matched else "false"
        return NodeExecutionResult(
            output=f"{context.node['title']}：条件判断结果为 {branch}。",
            selected_handles={branch},
            inputs=context.inputs,
            outputs={"matched": matched, "selectedHandle": branch},
        )
