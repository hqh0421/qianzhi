from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.core.agent.subagent import SubAgentDefinition, SubAgentResult
from app.services.agent_definition_resolver import ResolvedAgentDefinition
from app.services.workspace_agent_run_service import WorkspaceAgentRunService


class FakeConversationRepository:
    def __init__(self, conversation=None, history=None):
        self.conversation = conversation
        self.history = history or []
        self.added = []

    async def create(self, **kwargs):
        self.conversation = SimpleNamespace(
            id="conv-1", surface=kwargs["surface"], scope_type=kwargs["scope_type"],
            scope_id=kwargs["scope_id"], workspace_id=kwargs["workspace_id"],
        )
        return self.conversation

    async def get(self, conversation_id, workspace_id):
        return self.conversation if self.conversation and self.conversation.id == conversation_id else None

    async def list_messages(self, conversation_id, workspace_id, limit=20):
        return self.history[-limit:]

    async def add_message(self, conversation, **kwargs):
        self.added.append(kwargs)


class FakeRegistry:
    def __init__(self):
        self.allowed = None

    def filtered(self, allowed):
        self.allowed = allowed
        return self


def resolved_agent():
    return ResolvedAgentDefinition(
        definition=SubAgentDefinition(
            name="workspace_agent_a1_r3", description="测试智能体",
            system_prompt="完成任务", tools=["web_search"], max_steps=4,
        ),
        source="workspace", agent_id="a1", revision=3,
    )


@pytest.mark.asyncio
async def test_direct_run_creates_scoped_conversation_and_persists_turn():
    service = WorkspaceAgentRunService(SimpleNamespace())
    conversations = FakeConversationRepository(
        history=[SimpleNamespace(role="user", content="上一问"), SimpleNamespace(role="assistant", content="上一答")]
    )
    service._conversations = conversations
    registry = FakeRegistry()
    runtime_result = SubAgentResult(ok=True, content="本轮答案", tool_calls=[{"name": "web_search"}])

    with (
        patch("app.services.workspace_agent_run_service.AgentDefinitionResolver") as resolver_cls,
        patch("app.services.workspace_agent_run_service.load_workspace_agent_tool_registry", new=AsyncMock(return_value=registry)),
        patch("app.services.workspace_agent_run_service.run_subagent", new=AsyncMock(return_value=runtime_result)) as runtime,
    ):
        resolver_cls.return_value.resolve_current_published = AsyncMock(return_value=resolved_agent())
        response = await service.run(
            workspace_id="ws1", agent_id="a1", prompt="新问题",
            model_config=SimpleNamespace(model="model-x"), actor_user_id="u1",
        )

    assert response.status == "succeeded"
    assert response.revision == 3
    assert response.conversation_id == "conv-1"
    assert registry.allowed == {"web_search"}
    assert [item["role"] for item in conversations.added] == ["user", "assistant"]
    task = runtime.await_args.args[1]
    assert "上一问" in task and "上一答" in task and "新问题" in task


@pytest.mark.asyncio
async def test_approval_resume_does_not_duplicate_user_message():
    conversation = SimpleNamespace(
        id="conv-1", surface="user_agent", scope_type="workspace_agent",
        scope_id="a1", workspace_id="ws1",
    )
    service = WorkspaceAgentRunService(SimpleNamespace())
    conversations = FakeConversationRepository(conversation=conversation)
    service._conversations = conversations
    approval_result = SubAgentResult(
        ok=False, content="", approval_required=True,
        approval_requests=[{"toolCallKey": "key-1"}], resume_snapshot={"step": 1},
    )

    with (
        patch("app.services.workspace_agent_run_service.AgentDefinitionResolver") as resolver_cls,
        patch("app.services.workspace_agent_run_service.load_workspace_agent_tool_registry", new=AsyncMock(return_value=FakeRegistry())),
        patch("app.services.workspace_agent_run_service.run_subagent", new=AsyncMock(return_value=approval_result)),
    ):
        resolver_cls.return_value.resolve_current_published = AsyncMock(return_value=resolved_agent())
        response = await service.run(
            workspace_id="ws1", agent_id="a1", prompt="继续",
            model_config=SimpleNamespace(model="model-x"), actor_user_id="u1",
            conversation_id="conv-1", approved_tool_call_keys={"key-1"},
            resume_snapshot={"step": 1},
        )

    assert response.status == "approval_required"
    assert conversations.added == []


@pytest.mark.asyncio
async def test_trial_run_executes_current_draft_without_publishing():
    service = WorkspaceAgentRunService(SimpleNamespace())
    conversations = FakeConversationRepository()
    service._conversations = conversations
    draft_row = SimpleNamespace(
        status="draft", revision=5,
        draft_spec={
            "name": "草稿助手", "description": "试运行",
            "instructions": "回答问题", "toolNames": [],
            "workflowRefs": [], "maxSteps": 3,
        },
    )

    class FakeCatalog:
        def __init__(self, session):
            pass

        async def get_agent(self, workspace_id, agent_id):
            return draft_row

        async def _resolve_workflow_refs(self, workspace_id, refs):
            return []

    with (
        patch("app.services.workspace_agent_run_service.WorkspaceAgentCatalogService", FakeCatalog),
        patch("app.services.workspace_agent_run_service.load_workspace_agent_tool_registry", new=AsyncMock(return_value=FakeRegistry())),
        patch("app.services.workspace_agent_run_service.run_subagent", new=AsyncMock(return_value=SubAgentResult(ok=True, content="试运行成功"))) as runtime,
    ):
        response = await service.run(
            workspace_id="ws1", agent_id="a1", prompt="测试",
            model_config=SimpleNamespace(model="model-x"), actor_user_id="u1", trial=True,
        )

    assert response.status == "succeeded"
    assert response.revision == 5
    assert conversations.conversation.surface == "user_agent_trial"
    assert runtime.await_args.args[0].name == "workspace_agent_a1_trial"
    assert draft_row.status == "draft"
