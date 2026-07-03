"""Explicit unsupported node handlers.

These handlers must not pretend that external side effects have completed.
They fail clearly so workflow traces remain trustworthy in production.
"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import StaticMessageNodeHandler


class UnsupportedNodeHandler(StaticMessageNodeHandler):
    message = "节点暂未接入真实执行器。"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        message = f"{context.node['title']}：{self.message}"
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={"implemented": False, "nodeType": self.node_type},
            error=message,
        )


class ParallelNodeHandler(StaticMessageNodeHandler):
    node_type = "parallel"
    message = "并行分支已汇合。"


class ErrorNodeHandler(StaticMessageNodeHandler):
    node_type = "error"
    message = "已执行降级逻辑。"


class ToolNodeHandler(UnsupportedNodeHandler):
    node_type = "tool"
    message = "通用工具调用尚未接入工具注册表/凭据执行链路。"


class SubflowNodeHandler(UnsupportedNodeHandler):
    node_type = "subflow"
    message = "子流程调用尚未接入工作流嵌套执行链路。"


class FileSearchNodeHandler(UnsupportedNodeHandler):
    node_type = "file-search"
    message = "文件检索尚未接入文件库执行链路。"


class WeatherNodeHandler(UnsupportedNodeHandler):
    node_type = "weather"
    message = "天气查询尚未配置真实天气服务。"


class HumanInTheLoopNodeHandler(UnsupportedNodeHandler):
    node_type = "human_in_the_loop"
    message = "人工审批需要持久化等待/恢复机制，当前尚未接入。"


class TtsNodeHandler(UnsupportedNodeHandler):
    node_type = "tts"
    message = "TTS 尚未配置真实语音服务。"
