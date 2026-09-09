import asyncio
from types import SimpleNamespace

from app.schemas.agent_chat import AgentChatRequest
from app.schemas.agent_runtime import AgentCitation, AgentRuntimeRunResponse
from app.services.agent_branch_resolver import AgentBranch
from app.services.agent_chat_handlers.workspace_agent_handler import handle_workspace_agent_chat


def test_waiting_approval_requests_are_persisted_with_assistant_message(monkeypatch):
    added_messages: list[dict] = []

    class _Repository:
        async def add_message(self, _conversation, **kwargs):
            added_messages.append(kwargs)
            return SimpleNamespace()

        async def list_messages(self, *_args, **_kwargs):
            return []

    conversation = SimpleNamespace(id="conversation-1", workspace_id="workspace-1")
    session_context = SimpleNamespace(conversation=conversation, repository=_Repository())
    approval_request = {
        "tool": "workflow",
        "arguments": {"task": "列出工作流"},
        "approvalKey": "approval-key-1",
        "approvalId": "approval-state-1",
        "approvalKeys": ["approval-key-1"],
    }

    async def resolve_session(*_args, **_kwargs):
        return session_context

    async def run_runtime(**_kwargs):
        return AgentRuntimeRunResponse(
            content="操作已暂停，等待你批准后继续执行。",
            status="waiting_approval",
            model="mock-agent",
            tokens={"prompt": 1, "completion": 1, "total": 2},
            structured={
                "approvalId": "approval-state-1",
                "approvalRequests": [approval_request],
            },
            citations=[AgentCitation(type="web", title="行情来源", url="https://example.com/a-share", sourceIndex=1)],
        )

    async def compress_history(*_args, **_kwargs):
        return []

    async def skip_title(*_args, **_kwargs):
        return None

    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.resolve_agent_session",
        resolve_session,
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.run_workspace_agent_runtime",
        run_runtime,
    )
    monkeypatch.setattr(
        "app.services.context_compression_service.compress_if_needed",
        compress_history,
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.auto_title_after_first_turn",
        skip_title,
    )

    response = asyncio.run(
        handle_workspace_agent_chat(
            SimpleNamespace(),
            AgentBranch(
                surface="workspace_agent",
                scope_type="workspace",
                scope_id="workspace-1",
                workflow_id=None,
                workspace_id="workspace-1",
            ),
            AgentChatRequest(
                surface="workspace_agent",
                prompt="列出当前工作区的工作流",
                workspaceId="workspace-1",
                approvalMode="ask_every_time",
            ),
        )
    )

    assert response.status == "waiting_approval"
    assert response.approval_requests == [approval_request]
    assert added_messages[-1]["role"] == "assistant"
    assert added_messages[-1]["metadata"]["approvalRequests"] == [approval_request]
    assert added_messages[-1]["metadata"]["citations"][0]["url"] == "https://example.com/a-share"


def test_native_approval_resume_rebuilds_profile_for_checkpoint_binding(monkeypatch):
    captured: dict = {}

    class _Repository:
        async def add_message(self, _conversation, **_kwargs):
            return SimpleNamespace()

        async def list_messages(self, *_args, **_kwargs):
            return []

    conversation = SimpleNamespace(id="conversation-native-resume", workspace_id="workspace-native")
    session_context = SimpleNamespace(conversation=conversation, repository=_Repository())

    async def resolve_session(*_args, **_kwargs):
        return session_context

    async def get_state(*_args, **_kwargs):
        return None

    async def list_skills(*_args, **_kwargs):
        return []

    async def run_runtime(**kwargs):
        captured.update(kwargs)
        return AgentRuntimeRunResponse(content="完成", status="succeeded", model="mock-agent", tokens={})

    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.resolve_agent_session",
        resolve_session,
    )
    monkeypatch.setattr("app.services.agent_runtime_state_service.get_runtime_state", get_state)
    monkeypatch.setattr(
        "app.repositories.workspace_skill_repository.WorkspaceSkillRepository.list",
        list_skills,
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.run_workspace_agent_runtime",
        run_runtime,
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.settings.agent_runtime_backend",
        "native",
    )

    asyncio.run(
        handle_workspace_agent_chat(
            SimpleNamespace(execute=True, add=lambda *_args: None),
            AgentBranch(
                surface="workspace_agent",
                scope_type="workspace",
                scope_id="workspace-native",
                workflow_id=None,
                workspace_id="workspace-native",
            ),
            AgentChatRequest(
                surface="workspace_agent",
                prompt="批准",
                workspaceId="workspace-native",
                conversationId="conversation-native-resume",
                approvalId="native:thread",
                approvalDecision="approve",
                approvedToolCallKeys={"key-1"},
            ),
        )
    )

    assert captured["system_prompt"]
    assert "workspace-native" in captured["system_prompt"]
    assert captured["approval_id"] == "native:thread"


def test_workspace_agent_forwards_server_trusted_actor_to_runtime(monkeypatch):
    captured: dict = {}

    class _Repository:
        async def add_message(self, _conversation, **_kwargs):
            return SimpleNamespace()

        async def list_messages(self, *_args, **_kwargs):
            return []

    conversation = SimpleNamespace(id="conversation-actor", workspace_id="workspace-actor")
    session_context = SimpleNamespace(conversation=conversation, repository=_Repository())

    async def resolve_session(*_args, **_kwargs):
        return session_context

    async def run_runtime(**kwargs):
        captured.update(kwargs)
        return AgentRuntimeRunResponse(content="完成", status="succeeded", model="mock-agent", tokens={})

    async def compress_history(*_args, **_kwargs):
        return []

    async def skip_title(*_args, **_kwargs):
        return None

    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.resolve_agent_session",
        resolve_session,
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.run_workspace_agent_runtime",
        run_runtime,
    )
    monkeypatch.setattr("app.services.context_compression_service.compress_if_needed", compress_history)
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.auto_title_after_first_turn",
        skip_title,
    )

    asyncio.run(
        handle_workspace_agent_chat(
            SimpleNamespace(),
            AgentBranch(
                surface="workspace_agent",
                scope_type="workspace",
                scope_id="workspace-actor",
                workflow_id=None,
                workspace_id="workspace-actor",
            ),
            AgentChatRequest(surface="workspace_agent", prompt="读取我的 Gmail", workspaceId="workspace-actor"),
            trusted_actor_id="user-owner",
        )
    )

    assert captured["trusted_actor_id"] == "user-owner"


def test_workspace_agent_creates_and_scopes_a_new_workflow(monkeypatch):
    captured: dict = {}

    class _Repository:
        async def add_message(self, _conversation, **_kwargs):
            return SimpleNamespace()

        async def list_messages(self, *_args, **_kwargs):
            return []

    conversation = SimpleNamespace(id="conversation-new", workspace_id="workspace-new")
    session_context = SimpleNamespace(conversation=conversation, repository=_Repository())

    async def resolve_session(*_args, **_kwargs):
        return session_context

    async def save_workflow(_session, workflow, *, tenant_id):
        captured["savedWorkflow"] = workflow
        captured["saveTenant"] = tenant_id
        return {**workflow, "id": "wf_new"}

    async def get_workflow(_session, workflow_id, *, tenant_id):
        captured["loadedWorkflowId"] = workflow_id
        captured["loadTenant"] = tenant_id
        return {"id": workflow_id, "name": "请假审批工作流", "nodes": [], "edges": []}

    async def run_runtime(**kwargs):
        captured.update(kwargs)
        return AgentRuntimeRunResponse(content="已创建", status="succeeded", model="mock-agent", tokens={})

    async def compress_history(*_args, **_kwargs):
        return []

    async def skip_title(*_args, **_kwargs):
        return None

    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.resolve_agent_session", resolve_session
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.run_workspace_agent_runtime", run_runtime
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.workflow_service.save_workflow_db", save_workflow
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.workflow_service.get_workflow_db", get_workflow
    )
    monkeypatch.setattr("app.services.context_compression_service.compress_if_needed", compress_history)
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.auto_title_after_first_turn", skip_title
    )

    response = asyncio.run(
        handle_workspace_agent_chat(
            SimpleNamespace(),
            AgentBranch(
                surface="workspace_agent",
                scope_type="workspace",
                scope_id="workspace-new",
                workflow_id=None,
                workspace_id="workspace-new",
            ),
            AgentChatRequest(
                surface="workspace_agent",
                prompt="请创建一个新的请假审批工作流",
                workspaceId="workspace-new",
            ),
        )
    )

    assert captured["workflow_id"] == "wf_new"
    assert captured["saveTenant"] == "workspace-new"
    assert captured["loadedWorkflowId"] == "wf_new"
    assert response.workflow_id == "wf_new"
    assert response.workflow == {"id": "wf_new", "name": "请假审批工作流", "nodes": [], "edges": []}
