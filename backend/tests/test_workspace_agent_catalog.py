from types import SimpleNamespace

import pytest

from app.services.workspace_agent_catalog_service import WorkspaceAgentCatalogService, normalize_agent_draft_spec


def test_normalize_agent_draft_spec_builds_stable_v1_contract():
    result = normalize_agent_draft_spec({
        "name": " 内容助手 ",
        "description": " 生成内容 ",
        "category": "营销",
        "instructions": " 按品牌规范生成 ",
        "toolNames": ["web_search", "web_search", " file_read "],
        "workflowRefs": ["wf_2", "wf_1", "wf_1"],
        "maxSteps": 99,
        "runtimeMode": "plan-and-execute",
        "executionStrategy": "plan-and-execute",
    })

    assert result == {
        "schemaVersion": "1",
        "name": "内容助手",
        "description": "生成内容",
        "category": "营销",
        "instructions": "按品牌规范生成",
        "toolNames": ["file_read", "web_search"],
        "workflowRefs": ["wf_1", "wf_2"],
        "maxSteps": 20,
        "runtimeMode": "react",
        "executionStrategy": "plan_and_execute",
    }


def test_normalize_agent_draft_spec_rejects_unknown_execution_strategy():
    with pytest.raises(ValueError, match="executionStrategy"):
        normalize_agent_draft_spec({
            "name": "助手",
            "description": "说明",
            "instructions": "执行任务",
            "executionStrategy": "unknown",
        })


@pytest.mark.parametrize("field", ["name", "description", "instructions"])
def test_normalize_agent_draft_spec_requires_core_fields(field):
    payload = {"name": "助手", "description": "说明", "instructions": "执行任务"}
    payload[field] = ""
    with pytest.raises(ValueError):
        normalize_agent_draft_spec(payload)


@pytest.mark.asyncio
async def test_binding_pins_current_published_revision():
    service = WorkspaceAgentCatalogService.__new__(WorkspaceAgentCatalogService)
    agent = type("Agent", (), {"id": "agent_1", "status": "published", "revision": 4})()

    class Repo:
        async def get_binding(self, workspace_id, agent_id): return None
        async def add_binding(self, row): return row

    service._repo = Repo()

    async def get_agent(workspace_id, agent_id): return agent
    service.get_agent = get_agent
    binding = await service.set_binding("ws_1", "agent_1", enabled=True, actor_id="user_1")
    assert binding.workspace_id == "ws_1"
    assert binding.agent_id == "agent_1"
    assert binding.revision == 4
    assert binding.enabled is True


@pytest.mark.asyncio
async def test_workflow_refs_resolve_to_immutable_active_revisions(monkeypatch):
    service = WorkspaceAgentCatalogService(object())
    tool = SimpleNamespace(
        id="tool_1", tool_key="report", source_workflow_id="wf_1",
        active_revision_id="tool_rev_7",
    )

    async def fake_list(self, workspace_id, enabled_only=False):
        assert workspace_id == "ws_1" and enabled_only is True
        return [tool]

    monkeypatch.setattr("app.services.workflow_tool_service.WorkflowToolService.list_tools", fake_list)
    result = await service._resolve_workflow_refs("ws_1", ["wf_1", "workflow_tool_report"])
    assert result == [
        {"workflowToolId": "tool_1", "revisionId": "tool_rev_7", "registryName": "workflow_tool_report__rev_tool_rev_7"},
    ]


@pytest.mark.asyncio
async def test_workflow_refs_reject_missing_or_disabled_publication(monkeypatch):
    service = WorkspaceAgentCatalogService(object())

    async def fake_list(self, workspace_id, enabled_only=False):
        return []

    monkeypatch.setattr("app.services.workflow_tool_service.WorkflowToolService.list_tools", fake_list)
    with pytest.raises(ValueError, match="Workflow Tool"):
        await service._resolve_workflow_refs("ws_1", ["missing"])


@pytest.mark.asyncio
async def test_super_agent_generation_returns_validated_draft_without_saving(monkeypatch):
    service = WorkspaceAgentCatalogService(object())
    config = type("Config", (), {
        "provider_id": "openai", "base_url": "https://example.test", "api_key": "secret",
        "is_full_url": False, "model": "test-model", "max_tokens": 4000, "thinking_mode": False,
    })()

    async def fake_default(self, model_type, workspace_id): return config
    monkeypatch.setattr("app.services.model_service.ModelConfigService.get_default_config", fake_default)

    tool = type("Tool", (), {"name": "web_search", "title": "联网搜索", "description": "搜索网页", "exposed": True})()
    registry = type("Registry", (), {"list": lambda self: [tool]})()
    async def fake_registry(**kwargs): return registry
    monkeypatch.setattr("app.core.agent.dynamic_tools.registry_provider.load_agent_tool_registry", fake_registry)

    class Provider:
        async def chat_completion(self, **kwargs):
            return type("Response", (), {"text": '{"name":"调研助手","description":"联网调研","category":"研究","instructions":"搜索并给出来源","toolNames":["web_search"],"workflowRefs":[],"maxSteps":6}'})()
    monkeypatch.setattr("app.core.model.openai_provider.create_provider", lambda *args, **kwargs: Provider())

    result = await service.generate_draft("ws_1", "创建一个调研助手")
    assert result["schemaVersion"] == "1"
    assert result["runtimeMode"] == "react"
    assert result["executionStrategy"] == "auto"
    assert result["toolNames"] == ["web_search"]


@pytest.mark.asyncio
async def test_generation_passes_current_draft_and_requirement_history(monkeypatch):
    import json

    service = WorkspaceAgentCatalogService(object())
    config = type("Config", (), {
        "provider_id": "openai", "base_url": "https://example.test", "api_key": "secret",
        "is_full_url": False, "model": "test-model", "max_tokens": 4000, "thinking_mode": False,
    })()
    async def fake_default(self, model_type, workspace_id): return config
    monkeypatch.setattr("app.services.model_service.ModelConfigService.get_default_config", fake_default)
    registry = type("Registry", (), {"list": lambda self: []})()
    async def fake_registry(**kwargs): return registry
    monkeypatch.setattr("app.core.agent.dynamic_tools.registry_provider.load_agent_tool_registry", fake_registry)
    captured = {}

    class Provider:
        async def chat_completion(self, **kwargs):
            captured.update(kwargs)
            return type("Response", (), {"text": json.dumps({
                "name": "Research", "description": "Research agent", "category": "General",
                "instructions": "Return structured results", "toolNames": [], "workflowRefs": [], "maxSteps": 5,
            })})()

    monkeypatch.setattr("app.core.model.openai_provider.create_provider", lambda *args, **kwargs: Provider())
    await service.generate_draft(
        "ws_1", "Add structured output",
        current_draft={"name": "Research", "instructions": "Search first"},
        requirement_history=["Create research agent"],
    )
    payload = json.loads(captured["messages"][1]["content"])
    assert payload["currentDraft"]["instructions"] == "Search first"
    assert payload["requirementHistory"] == ["Create research agent"]
