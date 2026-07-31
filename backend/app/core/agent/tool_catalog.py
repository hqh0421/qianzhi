"""Built-in Copilot tool catalog.

对齐 sim：从 registry 导出一份标准化的 exposed tool catalog，供 API、runtime、copilot payload 共用。
"""

from __future__ import annotations

from typing import Any

from app.core.agent.tool_descriptions import get_copilot_tool_description
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry


def is_deferred_for_main_agent(tool: AgentToolDefinition) -> bool:
    if not tool.exposed:
        return False
    if tool.name in {
        "search_tools",
        "load_tool_detail",
        "create_workspace_skill",
        "inspect_workspace_skill",
    }:
        return False
    params = tool.params or {}
    if params.get("discovery"):
        return False
    if tool.defer_loading:
        return True
    if params.get("dynamic"):
        return True
    if tool.name in {
        "file_compress",
        "file_decompress",
        "file_manage_sharing",
        "browser_use_run_task",
        "browser_use_extract",
        "browser_use_screenshot",
        "browser_network_discover",
        "browser_workflow_run",
    }:
        return True
    if (tool.category or "").lower() == "mcp":
        return True
    if (tool.service or "").lower() == "mcp":
        return True
    if (tool.service or "").lower() in {"skill", "skill-runner"}:
        return True
    if tool.name in {"load_user_skill", "run_user_skill"}:
        return True
    return False


def strip_tool_input_schema(schema: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(schema, dict):
        return {}
    copied = dict(schema)
    copied.pop("title", None)
    copied.pop("$defs", None)
    properties = dict(copied.get("properties") or {})
    required = list(copied.get("required") or [])
    for key in ("workflow_id", "workflowId", "dry_run", "dryRun"):
        properties.pop(key, None)
        if key in required:
            required.remove(key)
    cleaned: dict[str, Any] = {
        "type": "object",
        "properties": properties,
    }
    if required:
        cleaned["required"] = required
    return cleaned


def build_tool_schema(tool: AgentToolDefinition) -> dict[str, Any]:
    input_schema = tool.input_schema_override or tool.input_model.model_json_schema()
    return {
        "name": tool.name,
        "title": tool.title,
        "description": get_copilot_tool_description(tool),
        "category": tool.category,
        "service": tool.service or tool.category,
        "inputSchema": strip_tool_input_schema(input_schema),
        "deferLoading": is_deferred_for_main_agent(tool),
        "executeLocally": tool.execute_locally,
        "params": dict(tool.params or {}),
        "oauth": dict(tool.oauth or {}) if tool.oauth else None,
        "exposed": tool.exposed,
    }


def get_exposed_tools(registry: AgentToolRegistry) -> list[AgentToolDefinition]:
    return [tool for tool in registry.list() if tool.exposed]


def build_exposed_tool_catalog(registry: AgentToolRegistry) -> list[dict[str, Any]]:
    return [build_tool_schema(tool) for tool in get_exposed_tools(registry)]
