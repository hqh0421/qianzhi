from types import SimpleNamespace

import pytest

from app.core.agent.subagent import SubAgentDefinition
from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._agent import AgentNodeHandler
from app.services.agent_definition_resolver import ResolvedAgentDefinition


class FakeRegistry:
    def __init__(self):
        self.allowed = None

    def filtered(self, allowed):
        self.allowed = allowed
        return self


@pytest.mark.asyncio
async def test_agent_node_executes_resolved_published_definition(monkeypatch):
    async def fake_resolve(self, *, workspace_id, config):
        assert workspace_id == "ws_1"
        assert config["agentRef"] == "workspace:agent_1:3"
        return ResolvedAgentDefinition(
            SubAgentDefinition(
                name="workspace_agent_agent_1_r3",
                description="测试",
                system_prompt="执行任务",
                tools=["file_read"],
                max_steps=6,
            ),
            "workspace",
            agent_id="agent_1",
            revision=3,
        )

    registry = FakeRegistry()

    async def fake_load_registry(**kwargs):
        return registry

    async def fake_run(definition, task, **kwargs):
        assert definition.name == "workspace_agent_agent_1_r3"
        assert task == "上游结果"
        assert kwargs["tool_registry"] is registry
        return SimpleNamespace(
            ok=True,
            content="执行完成",
            tokens={"total": 12},
            tool_calls=[],
            errors=[],
            approval_required=False,
            approval_requests=[],
            resume_snapshot=None,
        )

    monkeypatch.setattr("app.services.agent_definition_resolver.AgentDefinitionResolver.resolve", fake_resolve)
    monkeypatch.setattr("app.services.workspace_agent_tool_registry.load_workspace_agent_tool_registry", fake_load_registry)
    monkeypatch.setattr("app.core.agent.subagent.run_subagent", fake_run)

    context = NodeExecutionContext(
        node={"id": "agent_node", "type": "agent", "title": "内容助手", "config": {"agentRef": "workspace:agent_1:3"}},
        workflow={"id": "wf_1", "edges": []},
        user_input="用户输入",
        step_outputs={"start": "上游结果"},
        variables={},
        workspace_id="ws_1",
        actor_user_id="user_1",
        model_config=SimpleNamespace(model="test-model"),
        session=object(),
        inputs={"upstreamOutput": "上游结果", "resolvedConfig": {"agentRef": "workspace:agent_1:3"}},
    )

    result = await AgentNodeHandler().execute(context)
    assert result.status == "succeeded"
    assert result.output == "执行完成"
    assert result.outputs["agentSource"] == "workspace"
    assert result.outputs["agentRevision"] == 3
    assert registry.allowed == {"file_read"}
