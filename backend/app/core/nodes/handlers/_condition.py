"""Condition 节点处理器。对齐 Sim condition-handler 输出格式。"""

from __future__ import annotations

from typing import Any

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

        # 构建 Sim 兼容的输出字段
        # selectedPath: 选中分支的下游节点信息（由 edge-manager 在运行时填充）
        selected_path: dict[str, Any] = {
            "blockId": "",
            "blockType": "",
            "blockTitle": "",
        }

        outputs: dict[str, Any] = {
            # Sim 兼容字段
            "conditionResult": matched,
            "selectedPath": selected_path,
            "selectedOption": branch,
            # 兼容旧格式
            "matched": matched,
            "selectedHandle": branch,
        }

        return NodeExecutionResult(
            output=f"{context.node['title']}：条件判断结果为 {branch}。",
            selected_handles={branch},
            inputs=context.inputs,
            outputs=outputs,
        )
