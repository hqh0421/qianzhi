"""节点注册表。"""

from __future__ import annotations

from app.core.nodes.base import NodeHandler
from app.core.nodes.catalog import get_node_definition
from app.core.nodes.handlers import (
    ApiNodeHandler,
    CalculatorNodeHandler,
    ClassifierNodeHandler,
    CodeNodeHandler,
    ConditionNodeHandler,
    DatetimeNodeHandler,
    EndNodeHandler,
    EvaluatorNodeHandler,
    FileNodeHandler,
    FileParserNodeHandler,
    HumanApprovalNodeHandler,
    IterationNodeHandler,
    JsonNodeHandler,
    KnowledgeNodeHandler,
    ListNodeHandler,
    LlmNodeHandler,
    LoopNodeHandler,
    MergeNodeHandler,
    ParamExtractNodeHandler,
    ParallelNodeHandler,
    RouterNodeHandler,
    SearchNodeHandler,
    ScheduleTriggerNodeHandler,
    TableNodeHandler,
    TemplateNodeHandler,
    ToolNodeHandler,
    TranslateNodeHandler,
    VarAggNodeHandler,
    VariableNodeHandler,
    WaitNodeHandler,
)
from app.core.nodes.handlers._agent import AgentNodeHandler
from app.core.nodes.handlers._start import PatchedStartNodeHandler, PatchedWebhookNodeHandler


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

    def definition(self, node_type: str) -> dict[str, object] | None:
        definition = get_node_definition(node_type)
        if not definition:
            return None
        definition["handlerAvailable"] = self.has(node_type)
        return definition


def create_default_node_registry() -> NodeRegistry:
    registry = NodeRegistry()
    handlers: list[NodeHandler] = [
        PatchedStartNodeHandler(),
        PatchedWebhookNodeHandler(),
        ScheduleTriggerNodeHandler(),
        EndNodeHandler(),
        ConditionNodeHandler(),
        LoopNodeHandler(),
        IterationNodeHandler(),
        ParallelNodeHandler(),
        MergeNodeHandler(),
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
        ToolNodeHandler(),
        RouterNodeHandler(),
        WaitNodeHandler(),
        HumanApprovalNodeHandler(),
        SearchNodeHandler(),
        TranslateNodeHandler(),
        EvaluatorNodeHandler(),
        JsonNodeHandler(),
        ListNodeHandler(),
        KnowledgeNodeHandler(),
        FileParserNodeHandler(),
        FileNodeHandler(),
        TableNodeHandler(),
    ]
    for handler in handlers:
        registry.register(handler)
    return registry
