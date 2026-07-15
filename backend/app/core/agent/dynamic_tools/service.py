from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.core.agent.dynamic_tools.executors.http_executor import execute_http_tool
from app.core.agent.dynamic_tools.executors.mcp_executor import execute_mcp_tool
from app.core.agent.dynamic_tools.executors.skill_executor import execute_skill_tool
from app.core.agent.dynamic_tools.executors.unsupported_executor import execute_unsupported_tool
from app.core.agent.dynamic_tools.schema_builder import build_input_model
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.models.dynamic_tool import DynamicTool
from app.repositories.dynamic_tool_repository import DynamicToolRepository


class DynamicToolService:
    def __init__(self, session):
        self._repo = DynamicToolRepository(session)

    async def list_tools(self, workspace_id: str, enabled_only: bool = False) -> list[DynamicTool]:
        return await self._repo.list(workspace_id=workspace_id, enabled_only=enabled_only)

    async def save_tool(self, payload: dict[str, Any]) -> DynamicTool:
        record = {
            "id": str(payload.get("id") or uuid4().hex[:16]),
            "workspace_id": str(payload.get("workspace_id") or "default"),
            "name": str(payload["name"]).strip(),
            "title": str(payload.get("title") or payload["name"]).strip(),
            "description": str(payload.get("description") or "").strip(),
            "category": str(payload.get("category") or "integration").strip(),
            "service": str(payload.get("service") or payload.get("tool_type") or "dynamic").strip(),
            "tool_type": str(payload.get("tool_type") or "http").strip().lower(),
            "input_schema": payload.get("input_schema") or {"type": "object", "properties": {}},
            "config": payload.get("config") or {},
            "auth_config": payload.get("auth_config") or {},
            "enabled": bool(payload.get("enabled", True)),
            "exposed": bool(payload.get("exposed", True)),
        }
        return await self._repo.upsert(record)

    async def delete_tool(self, name: str, workspace_id: str) -> bool:
        return await self._repo.delete_by_name(name, workspace_id)

    def build_tool_definition(self, tool: DynamicTool) -> AgentToolDefinition:
        input_schema = tool.input_schema if isinstance(tool.input_schema, dict) else {"type": "object", "properties": {}}
        input_model = build_input_model(tool.name, input_schema)
        normalized_tool_type = str(tool.tool_type or "http").strip().lower()

        async def _executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
            if normalized_tool_type == "http":
                return await execute_http_tool(tool.config or {}, payload)
            if normalized_tool_type == "mcp":
                return await execute_mcp_tool(tool.name, tool.config or {}, payload)
            if normalized_tool_type == "skill":
                return await execute_skill_tool(tool.name, tool.config or {}, payload)
            return await execute_unsupported_tool(normalized_tool_type or "unknown")

        return AgentToolDefinition(
            name=tool.name,
            title=tool.title or tool.name,
            description=tool.description or f"Dynamic {normalized_tool_type} tool",
            category=tool.category or "integration",
            service=tool.service or normalized_tool_type,
            input_model=input_model,
            executor=_executor,
            defer_loading=False,
            execute_locally=(normalized_tool_type in {"http", "skill"}),
            params={"toolType": normalized_tool_type, "dynamic": True},
            oauth=tool.auth_config or None,
            exposed=tool.exposed,
            input_schema_override=input_schema,
        )
