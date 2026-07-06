from __future__ import annotations

from typing import Any

from app.core.agent.copilot_payload import build_openai_tool_schema, flatten_json_schema
from app.core.agent.tools.discovery import LoadToolDetailInput, SearchToolsInput
from app.core.agent.tools.registry import AgentToolExecutionResult, AgentToolRegistry
from pydantic import create_model


SUBAGENT_DISCOVERY_TOOL_NAMES = {"search_tools", "load_tool_detail"}


def build_subagent_progressive_loading_prompt() -> str:
    return (
        "当前默认只直接拿到 `search_tools` 和 `load_tool_detail`。\n"
        "当你需要查询或执行内部工具时，先用 `search_tools` 看摘要，"
        "再用 `load_tool_detail` 加载目标工具的完整参数 schema，然后再调用目标工具。"
    )


def build_subagent_discovery_tools() -> list[dict[str, Any]]:
    search_model = create_model("_SubagentSearchTool", __base__=SearchToolsInput)
    load_model = create_model("_SubagentLoadToolDetail", __base__=LoadToolDetailInput)
    return [
        build_openai_tool_schema(type("ToolLike", (), {
            "name": "search_tools",
            "description": (
                "Search this subagent's internal tools by keyword. "
                "Use before loading a tool's full schema."
            ),
            "input_model": search_model,
            "input_schema_override": search_model.model_json_schema(),
        })()),
        build_openai_tool_schema(type("ToolLike", (), {
            "name": "load_tool_detail",
            "description": (
                "Load full parameter schemas for this subagent's internal tools by exact tool name."
            ),
            "input_model": load_model,
            "input_schema_override": load_model.model_json_schema(),
        })()),
    ]


def build_subagent_loaded_tool_schema(tool_registry: AgentToolRegistry, tool_name: str) -> dict[str, Any] | None:
    tool_def = tool_registry.get(tool_name)
    if not tool_def:
        return None
    schema = flatten_json_schema(tool_def.input_model.model_json_schema())
    schema.pop("title", None)
    props = dict(schema.get("properties") or {})
    req = list(schema.get("required") or [])
    for key in ("workflow_id", "workflowId", "dry_run", "dryRun"):
        props.pop(key, None)
        if key in req:
            req.remove(key)
    cleaned: dict[str, Any] = {"type": "object", "properties": props}
    if req:
        cleaned["required"] = req
    return {
        "type": "function",
        "function": {
            "name": tool_def.name,
            "description": tool_def.description,
            "parameters": cleaned,
        },
    }


def search_subagent_tools(
    tool_names: list[str],
    tool_registry: AgentToolRegistry,
    payload: dict[str, Any],
) -> AgentToolExecutionResult:
    query = str(payload.get("query") or "").strip().lower()
    category = str(payload.get("category") or "").strip().lower()
    service = str(payload.get("service") or "").strip().lower()
    max_results = int(payload.get("maxResults", payload.get("max_results", 20)) or 20)
    results: list[dict[str, Any]] = []
    for tool_name in tool_names:
        tool_def = tool_registry.get(tool_name)
        if not tool_def:
            continue
        if category and (tool_def.category or "").lower() != category:
            continue
        tool_service = (tool_def.service or tool_def.category or "").lower()
        if service and tool_service != service:
            continue
        haystack = " ".join([
            tool_def.name,
            tool_def.title,
            tool_def.description,
            tool_def.category,
            tool_def.service or "",
        ]).lower()
        if query and query not in haystack:
            continue
        results.append({
            "name": tool_def.name,
            "title": tool_def.title,
            "description": tool_def.description,
            "category": tool_def.category,
            "service": tool_def.service or tool_def.category,
            "deferLoading": True,
        })
        if len(results) >= max_results:
            break
    note = (
        "Call load_tool_detail with exact toolNames before invoking an internal tool."
        if results
        else "No matching tools found."
    )
    return AgentToolExecutionResult(
        ok=True,
        summary=f"Found {len(results)} internal tool(s). {note}",
        data={"tools": results, "count": len(results), "note": note},
    )


def load_subagent_tool_detail(
    tool_names: list[str],
    tool_registry: AgentToolRegistry,
    payload: dict[str, Any],
) -> AgentToolExecutionResult:
    requested_names = payload.get("toolNames", payload.get("tool_names", [])) or []
    loaded_names: list[str] = []
    missing: list[str] = []
    tool_schemas: list[dict[str, Any]] = []
    catalog_items: list[dict[str, Any]] = []

    for item in requested_names:
        tool_name = str(item or "").strip()
        if not tool_name or tool_name not in tool_names:
            if tool_name:
                missing.append(tool_name)
            continue
        tool_def = tool_registry.get(tool_name)
        if not tool_def:
            missing.append(tool_name)
            continue
        tool_schema = build_subagent_loaded_tool_schema(tool_registry, tool_name)
        if not tool_schema:
            missing.append(tool_name)
            continue
        cleaned = tool_schema["function"]["parameters"]
        tool_schemas.append(tool_schema)
        catalog_items.append({
            "name": tool_def.name,
            "title": tool_def.title,
            "description": tool_def.description,
            "category": tool_def.category,
            "service": tool_def.service or tool_def.category,
            "inputSchema": cleaned,
            "deferLoading": True,
            "executeLocally": tool_def.execute_locally,
            "params": dict(tool_def.params or {}),
            "oauth": dict(tool_def.oauth or {}) if tool_def.oauth else None,
            "exposed": tool_def.exposed,
        })
        loaded_names.append(tool_def.name)

    summary = f"Loaded {len(loaded_names)} internal tool(s): {', '.join(loaded_names)}"
    if missing:
        summary += f". Missing: {', '.join(missing)}"
    return AgentToolExecutionResult(
        ok=True,
        summary=summary,
        data={
            "tools": catalog_items,
            "toolSchemas": tool_schemas,
            "loadedNames": loaded_names,
            "missing": missing,
        },
    )
