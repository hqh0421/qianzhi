"""Variable / VarAgg / ParamExtract 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler, StaticMessageNodeHandler


class VariableNodeHandler(BaseNodeHandler):
    node_type = "variable"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        variable_name = config.get("variableName") or config.get("name") or "value"
        value = config.get("value", self.upstream(context) or context.user_input)
        context.variables[str(variable_name)] = value
        return NodeExecutionResult(output=f"{context.node['title']}：变量 {variable_name} 已更新为 {value}")


class VarAggNodeHandler(StaticMessageNodeHandler):
    node_type = "var-agg"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        return NodeExecutionResult(output=f"{context.node['title']}：已聚合 {len(context.step_outputs)} 个分支输出。")


class ParamExtractNodeHandler(StaticMessageNodeHandler):
    node_type = "param-extract"
    message = "参数提取完成。"
