"""Agent tool registry and execution protocol."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict

from pydantic import BaseModel, ValidationError

from app.libs.logging import get_logger, safe_log_preview

logger = get_logger("agent.tools.registry")


ToolExecutor = Callable[[Dict[str, Any], Any], Awaitable["AgentToolExecutionResult"]]


@dataclass
class AgentToolExecutionResult:
    ok: bool
    summary: str
    data: dict[str, Any] | None = None
    workflow_diff: dict[str, Any] | None = None
    errors: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "summary": self.summary,
            "data": self.data or {},
            "workflowDiff": self.workflow_diff or {},
            "errors": self.errors or [],
        }


@dataclass
class AgentToolDefinition:
    name: str
    title: str
    description: str
    category: str
    input_model: type[BaseModel]
    executor: ToolExecutor
    service: str | None = None
    defer_loading: bool = True
    execute_locally: bool = False
    params: dict[str, Any] | None = None
    oauth: dict[str, Any] | None = None
    exposed: bool = True


def _strip_unknown_fields(model_cls: type[BaseModel], payload: dict[str, Any]) -> dict[str, Any]:
    """从 payload 中剥离 model_cls 未声明的字段。

    LLM（尤其是 mimo）经常在调用工具时多传上下文字段（如 workflowId），
    而 BaseSchema 的 extra="forbid" 会直接拒绝。此函数根据 schema 的字段定义
    动态计算合法 key 集合（包含 alias），仅保留合法字段。
    """
    valid_keys: set[str] = set()
    for field_name, field_info in model_cls.model_fields.items():
        valid_keys.add(field_name)
        if field_info.alias:
            valid_keys.add(field_info.alias)
        if field_info.validation_alias:
            valid_keys.add(field_info.validation_alias)
    return {k: v for k, v in payload.items() if k in valid_keys}


class AgentToolRegistry:
    def __init__(self):
        self._tools: dict[str, AgentToolDefinition] = {}

    def register(self, definition: AgentToolDefinition) -> None:
        self._tools[definition.name] = definition

    def get(self, tool_name: str) -> AgentToolDefinition | None:
        return self._tools.get(tool_name)

    def list(self) -> list[AgentToolDefinition]:
        return sorted(self._tools.values(), key=lambda item: (item.category, item.name))

    async def execute(self, tool_name: str, payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
        definition = self.get(tool_name)
        if not definition:
            supported = ", ".join(tool.name for tool in self.list())
            return AgentToolExecutionResult(
                ok=False,
                summary=f"工具 {tool_name} 不存在",
                errors=[f"未注册工具：{tool_name}", f"当前可用工具：{supported}"],
            )
        # 防御：LLM 可能传入 schema 未定义的额外字段（如 workflowId），
        # 在验证前自动剥离，避免 extra="forbid" 导致校验失败。
        cleaned = _strip_unknown_fields(definition.input_model, payload)
        try:
            validated = definition.input_model.model_validate(cleaned)
        except ValidationError as exc:
            error_details = exc.errors()
            messages = []
            for err in error_details:
                loc = " → ".join(str(x) for x in err.get("loc", []))
                msg = err.get("msg", "")
                messages.append(f"[{loc}] {msg}" if loc else msg)
            logger.warning(
                "Tool validation failed: tool=%s payload=%s errors=%s",
                tool_name,
                safe_log_preview(payload, 500),
                messages,
            )
            return AgentToolExecutionResult(
                ok=False,
                summary=f"工具 {tool_name} 参数不完整",
                errors=messages or [str(exc)],
            )
        try:
            return await definition.executor(validated.model_dump(), session)
        except Exception as exc:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"工具 {tool_name} 执行失败",
                errors=[str(exc)],
            )


def create_default_agent_tool_registry() -> AgentToolRegistry:
    from app.core.agent.tools.browser import register_browser_tools
    from app.core.agent.tools.edit_workflow import register_edit_workflow_tool
    from app.core.agent.tools.file_parser import register_file_parser_tools
    from app.core.agent.tools.knowledge import register_knowledge_tools
    from app.core.agent.tools.workflow import register_workflow_tools

    registry = AgentToolRegistry()
    register_workflow_tools(registry)
    register_edit_workflow_tool(registry)
    register_browser_tools(registry)
    register_knowledge_tools(registry)
    register_file_parser_tools(registry)
    return registry
