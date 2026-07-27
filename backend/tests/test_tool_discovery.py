from __future__ import annotations

import pytest

from app.core.agent.tools.discovery import register_discovery_tools
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.model import BaseSchema


class _EmptyInput(BaseSchema):
    pass


async def _noop_executor(payload, session) -> AgentToolExecutionResult:
    return AgentToolExecutionResult(ok=True, summary="ok")


def _tool(name: str, description: str) -> AgentToolDefinition:
    return AgentToolDefinition(
        name=name,
        title=name,
        description=description,
        category="skill",
        service="skill-runner",
        input_model=_EmptyInput,
        executor=_noop_executor,
    )


@pytest.mark.asyncio
async def test_search_tools_matches_each_whitespace_separated_keyword() -> None:
    registry = AgentToolRegistry()
    register_discovery_tools(registry)
    registry.register(_tool("load_user_skill", "Load a workspace skill by its exact name."))
    registry.register(_tool("run_user_skill", "Run an executable workspace skill."))

    result = await registry.execute(
        "search_tools",
        {"query": "load_user_skill run_user_skill"},
    )

    assert result.ok is True
    assert [tool["name"] for tool in result.data["tools"]] == [
        "load_user_skill",
        "run_user_skill",
    ]
