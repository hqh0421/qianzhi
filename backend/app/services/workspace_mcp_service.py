from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from app.config import settings
from app.core.agent.dynamic_tools.executors.mcp_executor import execute_mcp_tool
from app.core.agent.dynamic_tools.schema_builder import build_input_model
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.libs.encryption import decrypt_header_map, encrypt_header_map
from app.libs.outbound_url import validate_outbound_url, validate_templated_outbound_url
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

    async def _find_existing_server(
        self, workspace_id: str, server_id: str | None, name: str
    ) -> WorkspaceMcpServer | None:
        if server_id:
            found = await self._repo.get_server(workspace_id, server_id)
            if found is not None:
                return found
        session = getattr(self._repo, "_session", None)
        if session is None or not hasattr(session, "execute"):
            return None
        result = await session.execute(
            select(WorkspaceMcpServer).where(
                WorkspaceMcpServer.workspace_id == workspace_id,
                WorkspaceMcpServer.name == name,
            )
        )
        scalars = result.scalars() if result is not None else None
        return scalars.first() if scalars is not None else None

    async def _find_existing_tool(
        self, workspace_id: str, server_id: str, tool_id: str | None, name: str
    ) -> WorkspaceMcpTool | None:
        if tool_id:
            found = await self._repo.get_tool(workspace_id, tool_id)
            if found is not None:
                return found
        session = getattr(self._repo, "_session", None)
        if session is None or not hasattr(session, "execute"):
            return None
        result = await session.execute(
            select(WorkspaceMcpTool).where(
                WorkspaceMcpTool.server_id == server_id,
                WorkspaceMcpTool.name == name,
            )
        )
        scalars = result.scalars() if result is not None else None
        return scalars.first() if scalars is not None else None

    async def save_server(self, payload: dict[str, Any]) -> WorkspaceMcpServer:
        workspace_id = str(payload["workspace_id"]).strip()
        name = str(payload["name"]).strip()
        server_id = str(payload.get("id") or "").strip() or None
        endpoint = str(payload.get("endpoint") or "").strip()
        if endpoint:
            await validate_outbound_url(
                endpoint,
                allow_private_network=settings.integration_allow_private_network,
            )
        existing = await self._find_existing_server(workspace_id, server_id, name)
        encrypted_headers = encrypt_header_map(
            payload.get("headers") or {},
            existing=existing.headers if existing else None,
        )
        record = {
            "id": server_id or uuid4().hex[:16],
            "workspace_id": workspace_id,
            "name": name,
            "description": str(payload.get("description") or "").strip(),
            "endpoint": endpoint,
            "headers": encrypted_headers,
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
        workspace_id = str(payload["workspace_id"]).strip()
        server_id = str(payload["server_id"]).strip()
        name = str(payload["name"]).strip()
        tool_id = str(payload.get("id") or "").strip() or None
        raw_config = dict(payload.get("config") or {})
        tool_endpoint = str(raw_config.get("endpoint") or "").strip()
        if tool_endpoint:
            await validate_templated_outbound_url(
                tool_endpoint,
                allow_private_network=settings.integration_allow_private_network,
            )
        if isinstance(raw_config.get("headers"), dict):
            existing = await self._find_existing_tool(workspace_id, server_id, tool_id, name)
            existing_headers = (
                existing.config.get("headers")
                if existing and isinstance(existing.config, dict)
                else None
            )
            raw_config["headers"] = encrypt_header_map(
                raw_config.get("headers"),
                existing=existing_headers,
            )
        record = {
            "id": tool_id or uuid4().hex[:16],
            "server_id": server_id,
            "workspace_id": workspace_id,
            "name": name,
            "title": str(payload.get("title") or payload["name"]).strip(),
            "description": str(payload.get("description") or "").strip(),
            "tool_name": str(payload.get("tool_name") or payload["name"]).strip(),
            "input_schema": payload.get("input_schema") or {"type": "object", "properties": {}},
            "config": raw_config,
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
            tool_config = dict(tool.config or {})
            tool_headers = decrypt_header_map(tool_config.pop("headers", None) or {})
            merged_headers = {
                **decrypt_header_map(server.headers or {}),
                **tool_headers,
            }
            config = {
                "endpoint": server.endpoint,
                "headers": merged_headers,
                "serverId": server.id,
                "toolName": tool.tool_name or tool.name,
                **tool_config,
            }
            return await execute_mcp_tool(
                dynamic_name,
                config,
                payload,
                trusted_context={"workspace_id": server.workspace_id},
            )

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
