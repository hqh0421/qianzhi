from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.config import settings
from app.core.agent.dynamic_tools.executors.http_executor import execute_http_tool
from app.core.agent.dynamic_tools.executors.mcp_executor import execute_mcp_tool
from app.core.agent.dynamic_tools.executors.skill_executor import execute_skill_tool
from app.core.agent.dynamic_tools.executors.unsupported_executor import execute_unsupported_tool
from app.core.agent.dynamic_tools.schema_builder import build_input_model
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.libs.encryption import (
    decrypt_header_map,
    encrypt_header_map,
    encrypt_secret_dict,
    mask_secret_dict,
)
from app.libs.outbound_url import validate_templated_outbound_url
from app.models.dynamic_tool import DynamicTool
from app.repositories.dynamic_tool_repository import DynamicToolRepository


class DynamicToolService:
    def __init__(self, session):
        self._repo = DynamicToolRepository(session)

    async def list_tools(self, workspace_id: str, enabled_only: bool = False) -> list[DynamicTool]:
        return await self._repo.list(workspace_id=workspace_id, enabled_only=enabled_only)

    async def save_tool(self, payload: dict[str, Any]) -> DynamicTool:
        workspace_id = str(payload.get("workspace_id") or "default")
        name = str(payload["name"]).strip()
        tool_type = str(payload.get("tool_type") or "http").strip().lower()
        config = dict(payload.get("config") or {})
        auth_config = dict(payload.get("auth_config") or {})

        if tool_type == "http":
            raw_url = str(config.get("url") or "").strip()
            if raw_url:
                await validate_templated_outbound_url(
                    raw_url,
                    allow_private_network=settings.integration_allow_private_network,
                )
        elif tool_type == "mcp":
            raw_endpoint = str(config.get("endpoint") or "").strip()
            if raw_endpoint:
                await validate_templated_outbound_url(
                    raw_endpoint,
                    allow_private_network=settings.integration_allow_private_network,
                )

        existing = await self._repo.get_by_name(name, workspace_id)
        if isinstance(config.get("headers"), dict):
            existing_headers = (
                existing.config.get("headers")
                if existing and isinstance(existing.config, dict)
                else None
            )
            config["headers"] = encrypt_header_map(config.get("headers"), existing=existing_headers)
        if auth_config:
            auth_config = encrypt_secret_dict(
                auth_config,
                existing=existing.auth_config if existing and isinstance(existing.auth_config, dict) else None,
            )

        record = {
            "id": str(payload.get("id") or uuid4().hex[:16]),
            "workspace_id": workspace_id,
            "name": name,
            "title": str(payload.get("title") or payload["name"]).strip(),
            "description": str(payload.get("description") or "").strip(),
            "category": str(payload.get("category") or "integration").strip(),
            "service": str(payload.get("service") or payload.get("tool_type") or "dynamic").strip(),
            "tool_type": tool_type,
            "input_schema": payload.get("input_schema") or {"type": "object", "properties": {}},
            "config": config,
            "auth_config": auth_config,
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
            runtime_config = dict(tool.config or {})
            if isinstance(runtime_config.get("headers"), dict):
                runtime_config["headers"] = decrypt_header_map(runtime_config.get("headers"))
            if normalized_tool_type == "http":
                return await execute_http_tool(runtime_config, payload)
            if normalized_tool_type == "mcp":
                return await execute_mcp_tool(
                    tool.name,
                    runtime_config,
                    payload,
                    trusted_context={"workspace_id": tool.workspace_id},
                )
            if normalized_tool_type == "skill":
                return await execute_skill_tool(tool.name, runtime_config, payload)
            return await execute_unsupported_tool(normalized_tool_type or "unknown")

        return AgentToolDefinition(
            name=tool.name,
            title=tool.title or tool.name,
            description=tool.description or f"动态 {normalized_tool_type} 工具",
            category=tool.category or "integration",
            service=tool.service or normalized_tool_type,
            input_model=input_model,
            executor=_executor,
            defer_loading=False,
            execute_locally=(normalized_tool_type in {"http", "skill"}),
            params={"toolType": normalized_tool_type, "dynamic": True},
            oauth=mask_secret_dict(tool.auth_config) if tool.auth_config else None,
            exposed=tool.exposed,
            input_schema_override=input_schema,
        )
