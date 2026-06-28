"""End 节点处理器。"""

from __future__ import annotations

import json

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template


class EndNodeHandler(BaseNodeHandler):
    node_type = "end"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        outputs_config = config.get("outputs") or []
        rendered_outputs: dict[str, str] = {}

        if isinstance(outputs_config, list):
            for item in outputs_config:
                if not isinstance(item, dict):
                    continue
                variable_name = str(item.get("variable") or item.get("name") or "").strip()
                value_template = str(item.get("value") or item.get("valueTemplate") or "").strip()
                if not variable_name or not value_template:
                    continue
                rendered_outputs[variable_name] = render_template(
                    value_template,
                    context.user_input,
                    context.step_outputs,
                    context.variables,
                )

        if rendered_outputs:
            output = json.dumps(rendered_outputs, ensure_ascii=False)
            return NodeExecutionResult(output=output, inputs=context.inputs, outputs=rendered_outputs)

        upstream = self.upstream(context)
        output = upstream or context.user_input
        return NodeExecutionResult(output=output, inputs=context.inputs, outputs={"output": output})
