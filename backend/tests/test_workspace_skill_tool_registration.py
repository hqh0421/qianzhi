from unittest.mock import AsyncMock

import pytest

from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.core.agent.tool_catalog import is_deferred_for_main_agent
from app.models.workspace_skill import WorkspaceSkill


@pytest.mark.asyncio
async def test_verified_creator_registers_direct_skill_tools(monkeypatch) -> None:
    creator = WorkspaceSkill(
        id="creator-1",
        workspace_id="workspace-1",
        name="skill-creator",
        description="Create Skills",
        source_type="builtin",
        trust_status="verified",
        enabled=True,
        package_manifest={
            "metadata": {
                "execution": {
                    "runtime": "python",
                    "entrypoint": "scripts/main.py",
                    "timeoutSeconds": 30,
                }
            }
        },
    )
    monkeypatch.setattr(
        "app.core.agent.dynamic_tools.registry_provider.WorkspaceSkillService.list_skills",
        AsyncMock(return_value=[creator]),
    )
    monkeypatch.setattr(
        "app.core.agent.dynamic_tools.registry_provider.WorkspaceMcpService.list_tools",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        "app.core.agent.dynamic_tools.registry_provider.DynamicToolService.list_tools",
        AsyncMock(return_value=[]),
    )

    registry = await load_agent_tool_registry(AsyncMock(), workspace_id="workspace-1")

    for name in ("create_workspace_skill", "inspect_workspace_skill"):
        tool = registry.get(name)
        assert tool is not None
        assert is_deferred_for_main_agent(tool) is False
