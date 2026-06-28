"""标准化 stub 节点处理器（暂未实现真实逻辑）。"""

from __future__ import annotations

from app.core.nodes.handlers._base import StaticMessageNodeHandler


class ParallelNodeHandler(StaticMessageNodeHandler):
    node_type = "parallel"
    message = "并行分支已汇合。"


class ErrorNodeHandler(StaticMessageNodeHandler):
    node_type = "error"
    message = "已执行降级逻辑。"


class ToolNodeHandler(StaticMessageNodeHandler):
    node_type = "tool"
    message = "工具调用完成。"


class JsonNodeHandler(StaticMessageNodeHandler):
    node_type = "json"
    message = "JSON 处理完成。"


class ListNodeHandler(StaticMessageNodeHandler):
    node_type = "list"
    message = "列表处理完成。"


class SubflowNodeHandler(StaticMessageNodeHandler):
    node_type = "subflow"
    message = "子流程调用完成。"


class FileSearchNodeHandler(StaticMessageNodeHandler):
    node_type = "file-search"
    message = "文件检索完成。"


class WeatherNodeHandler(StaticMessageNodeHandler):
    node_type = "weather"
    message = "天气查询完成。"


class HumanInTheLoopNodeHandler(StaticMessageNodeHandler):
    node_type = "human_in_the_loop"
    message = "等待人工审批。"


class TtsNodeHandler(StaticMessageNodeHandler):
    node_type = "tts"
    message = "文本转语音完成。"
