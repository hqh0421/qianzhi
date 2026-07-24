"""节点处理器包，导出所有 handler 供 registry.py 使用。"""

from app.core.nodes.handlers._base import BaseNodeHandler, StaticMessageNodeHandler
from app.core.nodes.handlers._start import (
    StartNodeHandler, WebhookNodeHandler,
    PatchedStartNodeHandler, PatchedWebhookNodeHandler,
)
from app.core.nodes.handlers._agent import AgentNodeHandler
from app.core.nodes.handlers._end import EndNodeHandler
from app.core.nodes.handlers._llm import LlmNodeHandler
from app.core.nodes.handlers._code import CodeNodeHandler
from app.core.nodes.handlers._template import TemplateNodeHandler
from app.core.nodes.handlers._table import TableNodeHandler
from app.core.nodes.handlers._api import ApiNodeHandler
from app.core.nodes.handlers._tool import ToolNodeHandler
from app.core.nodes.handlers._condition import ConditionNodeHandler
from app.core.nodes.handlers._loop import LoopNodeHandler, IterationNodeHandler
from app.core.nodes.handlers._variable import VariableNodeHandler, VarAggNodeHandler, ParamExtractNodeHandler
from app.core.nodes.handlers._classifier import ClassifierNodeHandler
from app.core.nodes.handlers._datetime import DatetimeNodeHandler
from app.core.nodes.handlers._calculator import CalculatorNodeHandler
from app.core.nodes.handlers._json import JsonNodeHandler
from app.core.nodes.handlers._list import ListNodeHandler
from app.core.nodes.handlers._knowledge import KnowledgeNodeHandler
from app.core.nodes.handlers._router import RouterNodeHandler
from app.core.nodes.handlers._wait import WaitNodeHandler
from app.core.nodes.handlers._search import SearchNodeHandler
from app.core.nodes.handlers._translate import TranslateNodeHandler
from app.core.nodes.handlers._evaluator import EvaluatorNodeHandler
from app.core.nodes.handlers._notify import (
    NotifyNodeHandler, SlackNodeHandler, GmailNodeHandler,
    WeComNodeHandler, DiscordNodeHandler, EmailNodeHandler,
)
from app.core.nodes.handlers._stubs import (
    ParallelNodeHandler, ErrorNodeHandler,
    SubflowNodeHandler, FileSearchNodeHandler, WeatherNodeHandler,
    HumanInTheLoopNodeHandler, TtsNodeHandler,
)
from app.core.nodes.handlers._file_parser import FileParserNodeHandler
from app.core.nodes.handlers._file import FileNodeHandler

__all__ = [
    "BaseNodeHandler", "StaticMessageNodeHandler",
    "StartNodeHandler", "WebhookNodeHandler",
    "PatchedStartNodeHandler", "PatchedWebhookNodeHandler",
    "AgentNodeHandler", "EndNodeHandler",
    "TableNodeHandler",
    "LlmNodeHandler", "CodeNodeHandler", "TemplateNodeHandler",
    "ApiNodeHandler", "ConditionNodeHandler",
    "LoopNodeHandler", "IterationNodeHandler",
    "VariableNodeHandler", "VarAggNodeHandler", "ParamExtractNodeHandler",
    "ClassifierNodeHandler", "DatetimeNodeHandler", "CalculatorNodeHandler",
    "KnowledgeNodeHandler", "RouterNodeHandler", "WaitNodeHandler",
    "SearchNodeHandler", "TranslateNodeHandler", "EvaluatorNodeHandler",
    "NotifyNodeHandler", "SlackNodeHandler", "GmailNodeHandler",
    "WeComNodeHandler", "DiscordNodeHandler", "EmailNodeHandler",
    "ParallelNodeHandler", "ErrorNodeHandler", "ToolNodeHandler",
    "JsonNodeHandler", "ListNodeHandler", "SubflowNodeHandler",
    "FileSearchNodeHandler", "WeatherNodeHandler",
    "HumanInTheLoopNodeHandler", "TtsNodeHandler",
    "FileParserNodeHandler",
    "FileNodeHandler",
]
