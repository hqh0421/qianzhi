from types import SimpleNamespace

import pytest

from app.core.agent.subagent import SubAgentDefinition
from app.services.agent_definition_resolver import ResolvedAgentDefinition
from app.services.workspace_agent_tool_registry import load_workspace_agent_tool_registry


class FakeRegistry:
    def __init__(self):
        self.registered = []

    def register(self, definition):
        self.registered.append(definition)


@pytest.mark.asyncio
async def test_loader_registers_exact_pinned_workflow_revision(monkeypatch):
    registry = FakeRegistry()
    calls = []

    async def fake_registry(**kwargs):
        return registry

    class FakeWorkflowToolService:
        def __init__(self, session):
            pass

        async def get_by_id(self, workspace_id, workflow_tool_id):
            return SimpleNamespace(id=workflow_tool_id)

        def build_tool_definition(self, tool, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(name=kwargs["registry_name_override"])

    monkeypatch.setattr("app.services.workspace_agent_tool_registry.load_agent_tool_registry", fake_registry)
    monkeypatch.setattr("app.services.workspace_agent_tool_registry.WorkflowToolService", FakeWorkflowToolService)
    resolved = ResolvedAgentDefinition(
        SubAgentDefinition("a", "a", "a", ["workflow_tool_report__rev_rev7"]),
        "workspace",
        workflow_tools=({
            "workflowToolId": "tool1", "revisionId": "rev7",
            "registryName": "workflow_tool_report__rev_rev7",
        },),
    )

    result = await load_workspace_agent_tool_registry(
        session=object(), workspace_id="ws1", actor_user_id="u1", resolved=resolved,
    )

    assert result is registry
    assert calls == [{"revision_id": "rev7", "registry_name_override": "workflow_tool_report__rev_rev7"}]
    assert registry.registered[0].name == "workflow_tool_report__rev_rev7"
