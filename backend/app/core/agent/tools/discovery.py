from __future__ import annotations

from typing import Any

from pydantic import Field

from app.core.agent.copilot_payload import build_openai_tool_schema
from app.core.agent.tool_catalog import (
    build_exposed_tool_catalog,
    is_deferred_for_main_agent,
)
from app.core.agent.tools.registry import (
    AgentToolDefinition,
    AgentToolExecutionResult,
    AgentToolRegistry,
)
from app.schemas.model import BaseSchema

DISCOVERY_TOOL_NAMES = {"search_tools", "load_tool_detail"}


class SearchToolsInput(BaseSchema):
    query: str | None = Field(
        default=None,
        description=(
            "One or more whitespace-separated keywords for tool name, title, "
            "description, category, or service. A tool matching any keyword is returned."
        ),
    )
    category: str | None = Field(default=None, description="Optional category filter")
    service: str | None = Field(default=None, description="Optional service filter")
    deferred_only: bool = Field(
        default=True,
        alias="deferredOnly",
        description="Whether to return only deferred-load tools",
    )
    max_results: int = Field(
        default=20,
        alias="maxResults",
        ge=1,
        le=50,
        description="Maximum number of tools to return",
    )


class LoadToolDetailInput(BaseSchema):
    tool_names: list[str] = Field(
        default_factory=list,
        alias="toolNames",
        description="Exact tool names to load into the next model step",
        min_length=1,
    )


def register_discovery_tools(registry: AgentToolRegistry) -> None:
    async def _search_executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
        query = str(payload.get("query") or "").strip().lower()
        category = str(payload.get("category") or "").strip().lower()
        service = str(payload.get("service") or "").strip().lower()
        deferred_only = bool(payload.get("deferredOnly", payload.get("deferred_only", True)))
        max_results = int(payload.get("maxResults", payload.get("max_results", 20)) or 20)
        query_terms = query.split()

        ranked_results: list[tuple[int, str, dict[str, Any]]] = []
        for tool in build_exposed_tool_catalog(registry):
            name = str(tool.get("name") or "")
            if name in DISCOVERY_TOOL_NAMES:
                continue
            is_deferred = bool(tool.get("deferLoading"))
            if deferred_only and not is_deferred:
                continue
            if category and str(tool.get("category") or "").lower() != category:
                continue
            if service and str(tool.get("service") or "").lower() != service:
                continue
            haystack = " ".join(
                [
                    name,
                    str(tool.get("title") or ""),
                    str(tool.get("description") or ""),
                    str(tool.get("category") or ""),
                    str(tool.get("service") or ""),
                ]
            ).lower()
            matched_terms = sum(term in haystack for term in query_terms)
            if query_terms and not matched_terms:
                continue
            ranked_results.append(
                (
                    matched_terms,
                    name,
                    {
                        "name": name,
                        "title": str(tool.get("title") or ""),
                        "description": str(tool.get("description") or ""),
                        "category": str(tool.get("category") or ""),
                        "service": str(tool.get("service") or ""),
                        "deferLoading": is_deferred,
                    },
                )
            )

        ranked_results.sort(key=lambda item: (-item[0], item[1]))
        results = [item[2] for item in ranked_results[:max_results]]

        note = (
            "Call load_tool_detail with exact toolNames before invoking a deferred tool."
            if results
            else "No matching tools found."
        )
        return AgentToolExecutionResult(
            ok=True,
            summary=f"Found {len(results)} tool(s). {note}",
            data={"tools": results, "count": len(results), "note": note},
        )

    async def _load_detail_executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
        requested_names = payload.get("toolNames", payload.get("tool_names", [])) or []
        if not isinstance(requested_names, list):
            return AgentToolExecutionResult(
                ok=False,
                summary="toolNames must be an array",
                errors=["toolNames must be an array of exact tool names"],
            )

        found_tools: list[AgentToolDefinition] = []
        missing: list[str] = []
        for item in requested_names:
            name = str(item or "").strip()
            if not name:
                continue
            if name in DISCOVERY_TOOL_NAMES:
                missing.append(name)
                continue
            tool_def = registry.get(name)
            if not tool_def or not tool_def.exposed:
                missing.append(name)
                continue
            found_tools.append(tool_def)

        detailed_catalog = []
        runtime_schemas = []
        for tool_def in found_tools:
            tool_schema = next(
                (item for item in build_exposed_tool_catalog(registry) if item.get("name") == tool_def.name),
                None,
            )
            if tool_schema:
                detailed_catalog.append(tool_schema)
            runtime_schemas.append(build_openai_tool_schema(tool_def))

        loaded_names = [tool.name for tool in found_tools]
        summary = f"Loaded {len(loaded_names)} tool(s): {', '.join(loaded_names)}"
        if missing:
            summary += f". Missing: {', '.join(missing)}"
        return AgentToolExecutionResult(
            ok=True,
            summary=summary,
            data={
                "tools": detailed_catalog,
                "toolSchemas": runtime_schemas,
                "loadedNames": loaded_names,
                "missing": missing,
            },
        )

    registry.register(
        AgentToolDefinition(
            name="search_tools",
            title="Search Tools",
            description=(
                "Search deferred and workspace-specific tools by keyword/category/service. "
                "Use this before loading a deferred tool's full schema."
            ),
            category="system",
            service="discovery",
            input_model=SearchToolsInput,
            executor=_search_executor,
            defer_loading=False,
            execute_locally=True,
            params={"discovery": True},
        )
    )
    registry.register(
        AgentToolDefinition(
            name="load_tool_detail",
            title="Load Tool Detail",
            description=(
                "Load full parameter schemas for deferred tools by exact tool name "
                "so they can be called in later steps."
            ),
            category="system",
            service="discovery",
            input_model=LoadToolDetailInput,
            executor=_load_detail_executor,
            defer_loading=False,
            execute_locally=True,
            params={"discovery": True},
        )
    )


def get_main_agent_upfront_tool_names(registry: AgentToolRegistry) -> set[str]:
    upfront: set[str] = set(DISCOVERY_TOOL_NAMES)
    for tool in registry.list():
        if not tool.exposed:
            continue
        if tool.name in DISCOVERY_TOOL_NAMES:
            upfront.add(tool.name)
            continue
        if not is_deferred_for_main_agent(tool):
            upfront.add(tool.name)
    return upfront
