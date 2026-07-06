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

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        message = (
            f"{context.node['title']}：当前仅有前端占位，"
            "尚未接入真实并行分支调度、等待与汇合语义。"
        )
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={"implemented": False, "nodeType": self.node_type, "merged": False},
            error=message,
        )


class ErrorNodeHandler(StaticMessageNodeHandler):
    node_type = "error"
    message = "已执行降级逻辑。"


class ToolNodeHandler(UnsupportedNodeHandler):
    node_type = "tool"
    message = "通用工具调用尚未接入工具注册表驱动的真实执行链路。"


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

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        message = (
            f"{context.node['title']}：当前字段已向 Sim 的人工审批块对齐，"
            "但运行时仍缺少持久化等待与恢复链路，暂不能真正暂停并恢复工作流。"
        )
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={
                "implemented": False,
                "nodeType": self.node_type,
                "url": "",
                "resumeEndpoint": "",
                "response": config.get("builderData") or {},
                "submission": None,
                "resumeInput": config.get("inputFormat") or {},
                "submittedAt": None,
                "notifications": config.get("notification") or [],
            },
            error=message,
        )


class TtsNodeHandler(UnsupportedNodeHandler):
    node_type = "tts"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        provider = str(config.get("provider") or "openai")
        message = (
            f"{context.node['title']}：TTS 配置结构已向 Sim 对齐，"
            f"但尚未接入 {provider} 的真实语音服务。"
        )
        return NodeExecutionResult(
            status="failed",
            output=message,
            inputs=context.inputs,
            outputs={
                "implemented": False,
                "nodeType": self.node_type,
                "provider": provider,
                "format": config.get("responseFormat") or config.get("encoding") or config.get("outputFormat"),
                "characterCount": len(str(config.get("text") or "")),
                "audioUrl": "",
                "audioFile": None,
            },
            error=message,
        )
