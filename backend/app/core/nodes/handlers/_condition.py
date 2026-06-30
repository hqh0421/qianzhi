"""Condition 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import evaluate_condition_branch


class ConditionNodeHandler(BaseNodeHandler):
    node_type = "condition"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        matched, branch = evaluate_condition_branch(
            self.resolved_config(context),
            context.user_input,
            context.step_outputs,
            context.variables,
        )
        return NodeExecutionResult(
            output=f"{context.node['title']}：条件判断结果为 {branch}。",
            selected_handles={branch},
            inputs=context.inputs,
            outputs={"matched": matched, "selectedHandle": branch},
        )
