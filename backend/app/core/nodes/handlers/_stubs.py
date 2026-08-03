"""Explicit unsupported or partially aligned node handlers.

These handlers must not pretend that external side effects have completed.
They fail clearly so workflow traces remain trustworthy in production.
"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import StaticMessageNodeHandler


class UnsupportedNodeHandler(StaticMessageNodeHandler):
    message = "节点暂未接入真实执行器。"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        message = f"{context.node['title']}: {self.message}"
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={"implemented": False, "nodeType": self.node_type},
            error=message,
        )


class ParallelNodeHandler(UnsupportedNodeHandler):
    node_type = "parallel"
    message = "并行节点尚未接入真实执行器，请改用多个顺序分支。"


class HumanInTheLoopNodeHandler(UnsupportedNodeHandler):
    node_type = "human_in_the_loop"
    message = "人工审核节点尚未接入工作流执行器，请使用 Agent 审批流程。"


class TtsNodeHandler(UnsupportedNodeHandler):
    node_type = "tts"
    message = "语音合成节点尚未接入真实执行器。"
