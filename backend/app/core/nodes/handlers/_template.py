"""Template 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import build_template_context


class TemplateNodeHandler(BaseNodeHandler):
    node_type = "template"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        template = self.resolved_config(context).get("template", self.upstream(context) or context.user_input)
        if not isinstance(template, str):
            template = str(template)
        try:
            from jinja2 import StrictUndefined
            from jinja2.sandbox import SandboxedEnvironment

            environment = SandboxedEnvironment(
                autoescape=False,
                trim_blocks=False,
                lstrip_blocks=False,
                undefined=StrictUndefined,
            )
            compiled = environment.from_string(template)
            result = compiled.render(build_template_context(
                context.user_input, context.step_outputs, context.variables,
            ))
        except Exception as exc:
            message = f"模板渲染失败：{str(exc)[:200]}"
            return NodeExecutionResult(status="failed", output=message, error=message, inputs=context.inputs)
        return NodeExecutionResult(
            output=result or "模板处理完成", inputs=context.inputs,
            outputs={"result": result, "output": result},
        )
