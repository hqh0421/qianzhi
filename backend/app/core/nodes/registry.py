"""节点注册表。"""

from __future__ import annotations

from app.core.nodes.base import NodeHandler
from app.core.nodes.handlers import (
    AgentNodeHandler,
    ApiNodeHandler,
    CalculatorNodeHandler,
    ClassifierNodeHandler,
    CodeNodeHandler,
    ConditionNodeHandler,
    DatetimeNodeHandler,
    EndNodeHandler,
    ErrorNodeHandler,
    FileSearchNodeHandler,
    HttpNodeHandler,
    IterationNodeHandler,
    JsonNodeHandler,
    KnowledgeNodeHandler,
    ListNodeHandler,
    LlmNodeHandler,
    LoopNodeHandler,
    NotifyNodeHandler,
    ParallelNodeHandler,
    ParamExtractNodeHandler,
    StartNodeHandler,
    SubflowNodeHandler,
    TemplateNodeHandler,
    ToolNodeHandler,
    VarAggNodeHandler,
    VariableNodeHandler,
    WeatherNodeHandler,
    WebhookNodeHandler,
)


class NodeRegistry:
    """运行时节点处理器注册表。"""

    def __init__(self):
        self._handlers: dict[str, NodeHandler] = {}

    def register(self, handler: NodeHandler):
        self._handlers[handler.node_type] = handler

    def get(self, node_type: str) -> NodeHandler | None:
        return self._handlers.get(node_type)

    def has(self, node_type: str) -> bool:
        return node_type in self._handlers

    def supported_types(self) -> set[str]:
        return set(self._handlers)


def create_default_node_registry() -> NodeRegistry:
    registry = NodeRegistry()
    handlers: list[NodeHandler] = [
        StartNodeHandler(),
        WebhookNodeHandler(),
        EndNodeHandler(),
        ConditionNodeHandler(),
        LoopNodeHandler(),
        IterationNodeHandler(),
        ParallelNodeHandler(),
        ErrorNodeHandler(),
        LlmNodeHandler(),
        AgentNodeHandler(),
        ClassifierNodeHandler(),
        TemplateNodeHandler(),
        CodeNodeHandler(),
        VariableNodeHandler(),
        VarAggNodeHandler(),
        ParamExtractNodeHandler(),
        DatetimeNodeHandler(),
        CalculatorNodeHandler(),
        ApiNodeHandler(),
        HttpNodeHandler(),
        ToolNodeHandler(),
        JsonNodeHandler(),
        ListNodeHandler(),
        KnowledgeNodeHandler(),
        SubflowNodeHandler(),
        FileSearchNodeHandler(),
        WeatherNodeHandler(),
    ]
    for handler in handlers:
        registry.register(handler)
    for node_type in ("slack", "gmail", "wecom", "discord", "email"):
        notify_handler = NotifyNodeHandler()
        notify_handler.node_type = node_type
        registry.register(notify_handler)
    return registry
