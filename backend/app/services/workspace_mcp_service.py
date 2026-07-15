from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from app.config import settings
from app.core.agent.dynamic_tools.executors.mcp_executor import execute_mcp_tool
from app.core.agent.dynamic_tools.schema_builder import build_input_model
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.libs.outbound_url import validate_outbound_url
from app.models.workspace_mcp import WorkspaceMcpServer, WorkspaceMcpTool
from app.repositories.workspace_mcp_repository import WorkspaceMcpRepository


def _slug(value: str) -> str:
    lowered = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip()).strip("-").lower()
    return lowered or "tool"


class WorkspaceMcpService:
    def __init__(self, session):
        self._repo = WorkspaceMcpRepository(session)

    async def list_servers(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceMcpServer]:
        return await self._repo.list_servers(workspace_id, enabled_only=enabled_only)

    async def save_server(self, payload: dict[str, Any]) -> WorkspaceMcpServer:
        endpoint = str(payload.get("endpoint") or "").strip()
        if endpoint:
            await validate_outbound_url(
                endpoint,
                allow_private_network=settings.integration_allow_private_network,
            )
        record = {
            "id": str(payload.get("id") or uuid4().hex[:16]),
            "workspace_id": str(payload["workspace_id"]).strip(),
            "name": str(payload["name"]).strip(),
            "description": str(payload.get("description") or "").strip(),
            "endpoint": endpoint,
            "headers": payload.get("headers") or {},
            "enabled": bool(payload.get("enabled", True)),
        }
        return await self._repo.upsert_server(record)

    async def delete_server(self, workspace_id: str, server_id: str) -> bool:
        return await self._repo.delete_server(workspace_id, server_id)

    async def list_tools(
        self,
        workspace_id: str,
        enabled_only: bool = False,
    ) -> list[tuple[WorkspaceMcpTool, WorkspaceMcpServer]]:
        return await self._repo.list_tools(workspace_id, enabled_only=enabled_only)

    async def save_tool(self, payload: dict[str, Any]) -> WorkspaceMcpTool:
        record = {
            "id": str(payload.get("id") or uuid4().hex[:16]),
            "server_id": str(payload["server_id"]).strip(),
            "workspace_id": str(payload["workspace_id"]).strip(),
            "name": str(payload["name"]).strip(),
            "title": str(payload.get("title") or payload["name"]).strip(),
            "description": str(payload.get("description") or "").strip(),
            "tool_name": str(payload.get("tool_name") or payload["name"]).strip(),
            "input_schema": payload.get("input_schema") or {"type": "object", "properties": {}},
            "config": payload.get("config") or {},
            "enabled": bool(payload.get("enabled", True)),
            "exposed": bool(payload.get("exposed", True)),
        }
        return await self._repo.upsert_tool(record)

    async def delete_tool(self, workspace_id: str, tool_id: str) -> bool:
        return await self._repo.delete_tool(workspace_id, tool_id)

    def build_tool_definition(self, tool: WorkspaceMcpTool, server: WorkspaceMcpServer) -> AgentToolDefinition:
        input_schema = (
            tool.input_schema if isinstance(tool.input_schema, dict) else {"type": "object", "properties": {}}
        )
        input_model = build_input_model(tool.name, input_schema)
        dynamic_name = f"mcp-{server.id}-{_slug(tool.name)}"

        async def _executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
            config = {
                "endpoint": server.endpoint,
                "headers": server.headers or {},
                "serverId": server.id,
                "toolName": tool.tool_name or tool.name,
                **(tool.config or {}),
            }
            return await execute_mcp_tool(dynamic_name, config, payload)

        return AgentToolDefinition(
            name=dynamic_name,
            title=tool.title or tool.name,
            description=tool.description or f"MCP tool {tool.name} from {server.name}",
            category="mcp",
            service="mcp",
            input_model=input_model,
            executor=_executor,
            defer_loading=False,
            execute_locally=False,
            params={
                "workspaceId": server.workspace_id,
                "serverId": server.id,
                "serverName": server.name,
                "toolId": tool.id,
                "toolType": "mcp",
                "dynamic": True,
            },
            exposed=tool.exposed,
            input_schema_override=input_schema,
        )
