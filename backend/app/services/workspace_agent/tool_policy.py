"""Tool policy for the workspace super-agent entrypoint."""

from __future__ import annotations

from app.schemas.agent_runtime import AgentRuntimeToolConfig


WORKSPACE_AGENT_ALLOWED_TOOL_NAMES = (
    "workflow",
    "knowledge",
    "search_tools",
    "load_tool_detail",
)


def build_workspace_agent_tool_configs() -> list[AgentRuntimeToolConfig]:
    return [
        AgentRuntimeToolConfig(name=name, params={}, usageControl="auto")
        for name in WORKSPACE_AGENT_ALLOWED_TOOL_NAMES
    ]


def get_workspace_agent_allowed_tool_names() -> set[str]:
    return set(WORKSPACE_AGENT_ALLOWED_TOOL_NAMES)
