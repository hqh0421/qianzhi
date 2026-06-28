"""Template 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class TemplateNodeHandler(BaseNodeHandler):
    node_type = "template"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        template = self.resolved_config(context).get("template", self.upstream(context) or context.user_input)
        result = template if isinstance(template, str) else str(template)
        return NodeExecutionResult(output=result or "模板处理完成", inputs=context.inputs, outputs={"result": result})
