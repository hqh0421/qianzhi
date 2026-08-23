from types import SimpleNamespace

import pytest

from app.services.agent_definition_resolver import (
    AgentDefinitionResolver,
    draft_spec_v1_to_subagent_definition,
)


class FakeAgentRepository:
    def __init__(self, *, status="published"):
        self.agent = SimpleNamespace(id="agent_1", status=status)
        self.revision = SimpleNamespace(snapshot={
            "schemaVersion": "1",
            "name": "内容助手",
            "description": "生成内容",
            "instructions": "严格按要求生成内容",
            "toolNames": ["web_search"],
            "workflowRefs": [],
            "resolvedWorkflowTools": [{
                "workflowToolId": "tool_1",
                "revisionId": "tool_rev_7",
                "registryName": "workflow_tool_report__rev_tool_rev_7",
            }],
            "maxSteps": 7,
            "runtimeMode": "react",
            "revision": 3,
        })

    async def get(self, workspace_id, agent_id):
        return self.agent if workspace_id == "ws_1" and agent_id == "agent_1" else None

    async def get_revision(self, workspace_id, agent_id, revision):
        return self.revision if workspace_id == "ws_1" and agent_id == "agent_1" and revision == 3 else None


def test_draft_spec_adapter_builds_runtime_definition():
    definition = draft_spec_v1_to_subagent_definition({
        "schemaVersion": "1",
        "description": "测试",
        "instructions": "执行任务",
        "toolNames": ["file_read"],
        "maxSteps": 9,
        "runtimeMode": "react",
    }, runtime_name="workspace_agent_a_r1")
    assert definition.name == "workspace_agent_a_r1"
    assert definition.system_prompt.startswith("执行任务")
    assert "意图确认协议（强制）" in definition.system_prompt
    assert "`[需要澄清]`" in definition.system_prompt
    assert definition.tools == ["file_read"]
    assert definition.max_steps == 9
    assert definition.execution_strategy == "auto"


@pytest.mark.asyncio
async def test_resolver_supports_allowed_system_agent_reference():
    result = await AgentDefinitionResolver().resolve(workspace_id="ws_1", config={"agentRef": "system:knowledge"})
    assert result.source == "system"
    assert result.agent_id == "knowledge"
    assert result.definition.name == "knowledge"


@pytest.mark.asyncio
async def test_resolver_blocks_workflow_system_agent_inside_workflow_node():
    with pytest.raises(ValueError, match="暂不允许"):
        await AgentDefinitionResolver().resolve(workspace_id="ws_1", config={"agentRef": "system:workflow"})


@pytest.mark.asyncio
async def test_resolver_binds_exact_published_workspace_revision():
    result = await AgentDefinitionResolver(repository=FakeAgentRepository()).resolve(
        workspace_id="ws_1", config={"agentRef": "workspace:agent_1:3"}
    )
    assert result.source == "workspace"
    assert result.revision == 3
    assert result.definition.name == "workspace_agent_agent_1_r3"
    assert result.definition.tools == ["web_search", "workflow_tool_report__rev_tool_rev_7"]
    assert result.workflow_tools[0]["revisionId"] == "tool_rev_7"
    assert result.definition.execution_strategy == "auto"


@pytest.mark.asyncio
async def test_resolver_rejects_disabled_workspace_agent():
    with pytest.raises(ValueError, match="已停用"):
        await AgentDefinitionResolver(repository=FakeAgentRepository(status="disabled")).resolve(
            workspace_id="ws_1", config={"agentRef": "workspace:agent_1:3"}
        )


@pytest.mark.asyncio
async def test_resolver_keeps_inline_agent_compatible():
    result = await AgentDefinitionResolver().resolve(workspace_id="ws_1", config={
        "agentRef": "inline",
        "instruction": "分析输入",
        "tools": [{"name": "file_read"}],
        "maxSteps": 6,
    })
    assert result.source == "inline"
    assert result.definition.system_prompt.startswith("分析输入")
    assert "意图确认协议（强制）" in result.definition.system_prompt
    assert result.definition.tools == ["file_read"]


@pytest.mark.asyncio
async def test_runtime_attaches_enabled_workspace_agent_binding(monkeypatch):
    from app.core.agent.runtime import _attach_bound_workspace_agents
    from app.core.agent.subagent import SubAgentRegistry

    class FakeRuntimeRepo:
        def __init__(self, session): pass

        async def list_bindings(self, workspace_id, enabled_only=False):
            assert enabled_only is True
            return [SimpleNamespace(agent_id="agent_1", revision=3)]

        async def get(self, workspace_id, agent_id):
            return SimpleNamespace(status="published")

        async def get_revision(self, workspace_id, agent_id, revision):
            return FakeAgentRepository().revision

    monkeypatch.setattr("app.repositories.workspace_agent_repository.WorkspaceAgentRepository", FakeRuntimeRepo)
    registry = SubAgentRegistry()
    await _attach_bound_workspace_agents(object(), "ws_1", registry)
    definition = registry.get("workspace_agent_agent_1_r3")
    assert definition is not None
    assert definition.tools == ["web_search", "workflow_tool_report__rev_tool_rev_7"]
