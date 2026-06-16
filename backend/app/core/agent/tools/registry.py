"""Agent tool registry and execution protocol."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from pydantic import BaseModel


ToolExecutor = Callable[[dict[str, Any], Any | None], Awaitable["AgentToolExecutionResult"]]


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

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "inputSchema": self.input_model.model_json_schema(),
        }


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
        validated = definition.input_model.model_validate(payload)
        return await definition.executor(validated.model_dump(), session)


def create_default_agent_tool_registry() -> AgentToolRegistry:
    from app.core.agent.tools.browser import register_browser_tools
    from app.core.agent.tools.workflow import register_workflow_tools

    registry = AgentToolRegistry()
    register_workflow_tools(registry)
    register_browser_tools(registry)
    return registry
