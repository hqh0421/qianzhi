"""Tool policy for the workspace super-agent entrypoint."""

from __future__ import annotations

from app.schemas.agent_runtime import AgentRuntimeToolConfig
from app.services.agent_profiles.super_agent_profile import (
    build_default_super_agent_tool_configs,
    get_default_super_agent_allowed_tool_names,
)


def build_workspace_agent_tool_configs() -> list[AgentRuntimeToolConfig]:
    return build_default_super_agent_tool_configs()


def get_workspace_agent_allowed_tool_names() -> set[str]:
    return get_default_super_agent_allowed_tool_names()
