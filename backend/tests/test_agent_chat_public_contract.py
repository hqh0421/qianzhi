import asyncio
import json
from types import SimpleNamespace

from app.api.v1 import agent
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse


class _Session:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
        self.closed = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def close(self):
        self.closed += 1


def _response(*, status="succeeded", approval_requests=None):
    return AgentChatResponse(
        surface="workspace_agent",
        workspaceId="workspace-1",
        conversationId="conversation-1",
        content="等待批准" if status == "waiting_approval" else "完成",
        status=status,
        approvalRequests=approval_requests or [],
    )


def test_sync_chat_commits_waiting_approval(monkeypatch):
    session = _Session()

    async def get_config(*_args, **_kwargs):
        return SimpleNamespace(model="test")

    async def execute(*_args, **_kwargs):
        return _response(status="waiting_approval")

    monkeypatch.setattr(agent, "current_workspace_id", lambda: "workspace-1")
    monkeypatch.setattr(agent.session_factory, "create_session", lambda: session)
    monkeypatch.setattr(agent.ModelConfigService, "get_config", get_config)
    monkeypatch.setattr(agent.agent_chat_service, "execute_agent_chat", execute)

    wrapper = asyncio.run(
        agent.run_agent_chat(
            AgentChatRequest(surface="workspace_agent", prompt="执行操作"),
            context=SimpleNamespace(user=SimpleNamespace(id="user-1")),
        )
    )

    assert wrapper.result.status == "waiting_approval"
    assert (session.commits, session.rollbacks, session.closed) == (1, 0, 1)


def test_native_events_are_adapted_to_existing_public_event_names():
    assert agent._normalize_native_progress_event(
        {"type": "model", "phase": "started", "detail": {"attempt": 2}}
    ) == {"type": "model_step_started", "step": 2}
    assert agent._normalize_native_progress_event(
        {"type": "tool", "phase": "completed", "status": "failed", "name": "search", "detail": {"ok": False}}
    ) == {"type": "tool_completed", "tool": "search", "ok": False, "summary": "", "trace": {}}
    assert agent._normalize_native_progress_event({"type": "approval", "phase": "required"}) is None
    legacy = {"type": "subagent_started", "name": "research"}
    assert agent._normalize_native_progress_event(legacy) is legacy


def test_approval_event_key_supports_legacy_and_native_payloads():
    assert agent._approval_event_key({"approvalKey": "key-1"}) == "key-1"
    assert agent._approval_event_key({"tool": "publish", "arguments": {"value": "x"}}) == (
        '{"arguments": {"value": "x"}, "tool": "publish"}'
    )


def test_stream_publishes_native_steps_and_authoritative_approval(monkeypatch):
    session = _Session()
    approval = {
        "tool": "publish",
        "arguments": {"value": "x"},
        "approvalKey": "key-1",
        "approvalId": "native:thread-1",
        "approvalKeys": ["key-1"],
    }

    async def get_config(*_args, **_kwargs):
        return SimpleNamespace(model="test")

    async def execute(*_args, progress_callback=None, **_kwargs):
        await progress_callback(
            {"type": "model", "phase": "started", "status": "running", "detail": {"attempt": 1}}
        )
        await progress_callback(
            {"type": "model", "phase": "completed", "status": "succeeded", "detail": {"attempt": 1}}
        )
        await progress_callback(
            {"type": "approval", "phase": "required", "status": "waiting_approval", "name": "publish"}
        )
        return _response(status="waiting_approval", approval_requests=[approval])

    monkeypatch.setattr(agent, "current_workspace_id", lambda: "workspace-1")
    monkeypatch.setattr(agent.session_factory, "create_session", lambda: session)
    monkeypatch.setattr(agent.ModelConfigService, "get_config", get_config)
    monkeypatch.setattr(agent.agent_chat_service, "execute_agent_chat", execute)

    async def consume():
        response = await agent.run_agent_chat_stream(
            AgentChatRequest(surface="workspace_agent", prompt="发布"),
            context=SimpleNamespace(user=SimpleNamespace(id="user-1")),
        )
        return "".join([chunk async for chunk in response.body_iterator])

    stream = asyncio.run(consume())
    payloads = [json.loads(block.removeprefix("data: ")) for block in stream.strip().split("\n\n")]
    event_types = [payload["type"] for payload in payloads]

    assert "step:started" in event_types
    approval_payload = next(payload["data"] for payload in payloads if payload["type"] == "approval:required")
    assert approval_payload == approval
    assert payloads[-1]["type"] == "done"
    assert payloads[-1]["data"]["status"] == "waiting_approval"
    assert (session.commits, session.rollbacks, session.closed) == (1, 0, 1)
