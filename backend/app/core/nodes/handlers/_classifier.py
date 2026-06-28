"""Classifier 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class ClassifierNodeHandler(BaseNodeHandler):
    node_type = "classifier"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        classes = self.config(context).get("classes", [])
        if classes:
            return NodeExecutionResult(output=f"分类结果：{classes[0].get('name', '未知')}")
        return NodeExecutionResult(output="分类完成")
