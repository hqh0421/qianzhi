"""Loop / Iteration 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import parse_list_count


class LoopNodeHandler(BaseNodeHandler):
    node_type = "loop"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        list_expr = config.get("listVariable") or config.get("items") or self.upstream(context) or context.user_input
        rendered = list_expr if isinstance(list_expr, str) else str(list_expr)
        count = parse_list_count(rendered)
        context.variables["loopCount"] = count
        return NodeExecutionResult(
            output=f"{context.node['title']}：检测到 {count} 个待处理项，当前按简化模式完成循环。",
            selected_handles={"done"},
            inputs=context.inputs,
            outputs={"count": count, "selectedHandle": "done"},
        )


class IterationNodeHandler(LoopNodeHandler):
    node_type = "iteration"
