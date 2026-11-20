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
    ) == {
        "type": "tool_completed",
        "tool": "search",
        "ok": False,
        "summary": "",
        "trace": {},
        "durationMs": None,
    }
    duration_event = {
        "type": "tool",
        "phase": "completed",
        "status": "succeeded",
        "name": "web_search",
        "detail": {"ok": True, "duration_ms": 812},
    }
    assert agent._normalize_native_progress_event(duration_event)["durationMs"] == 812
    assert agent._normalize_native_progress_event(
        {"type": "model", "phase": "reasoning", "detail": {"delta": "内心推理"}}
    ) == {"type": "model_reasoning_delta", "text": "内心推理"}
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


def _stream_payloads(execute, monkeypatch):
    session = _Session()

    async def get_config(*_args, **_kwargs):
        return SimpleNamespace(model="test")

    monkeypatch.setattr(agent, "current_workspace_id", lambda: "workspace-1")
    monkeypatch.setattr(agent.session_factory, "create_session", lambda: session)
    monkeypatch.setattr(agent.ModelConfigService, "get_config", get_config)
    monkeypatch.setattr(agent.agent_chat_service, "execute_agent_chat", execute)

    async def consume():
        response = await agent.run_agent_chat_stream(
            AgentChatRequest(surface="workspace_agent", prompt="分析"),
            context=SimpleNamespace(user=SimpleNamespace(id="user-1")),
        )
        return "".join([chunk async for chunk in response.body_iterator])

    stream = asyncio.run(consume())
    return [json.loads(block.removeprefix("data: ")) for block in stream.strip().split("\n\n")]


def test_tool_round_stream_text_is_demoted_out_of_reply_body(monkeypatch):
    """工具轮叙述必须从回复正文降级进思考区，收尾轮文本保持正文 + 逐字流式。"""
    round1 = "让我先确认今天的日期，再确定最近一个交易日。"
    round2 = "A股今日收盘：沪指跌0.28%。"

    async def execute(*_args, progress_callback=None, **_kwargs):
        await progress_callback({"type": "model", "phase": "started", "status": "running", "detail": {"attempt": 1}})
        await progress_callback(
            {"type": "model", "phase": "streaming", "status": "running", "detail": {"delta": round1}}
        )
        await progress_callback(
            {
                "type": "model",
                "phase": "completed",
                "status": "succeeded",
                "detail": {"attempt": 1, "tool_calls": ["web_search"]},
            }
        )
        await progress_callback(
            {"type": "tool", "phase": "started", "status": "running", "name": "web_search", "detail": {}}
        )
        await progress_callback(
            {"type": "tool", "phase": "completed", "status": "succeeded", "name": "web_search", "detail": {"ok": True}}
        )
        await progress_callback({"type": "model", "phase": "started", "status": "running", "detail": {"attempt": 2}})
        await progress_callback(
            {"type": "model", "phase": "streaming", "status": "running", "detail": {"delta": round2}}
        )
        await progress_callback(
            {"type": "model", "phase": "completed", "status": "succeeded", "detail": {"attempt": 2, "tool_calls": []}}
        )
        return _response(status="succeeded")

    payloads = _stream_payloads(execute, monkeypatch)
    demotes = [payload for payload in payloads if payload["type"] == "chunk:demote"]
    chunks = [payload for payload in payloads if payload["type"] == "chunk"]

    # 恰好一次降级：工具轮的全部正文被迁走，收尾轮正文保留
    assert len(demotes) == 1
    assert demotes[0]["data"]["chars"] == len(round1)
    assert "".join(payload["data"]["text"] for payload in chunks) == round1 + round2

    # 时序：降级帧在工具轮 chunk 之后、收尾轮 chunk 之前
    round1_chunk_index = next(
        index
        for index, payload in enumerate(payloads)
        if payload["type"] == "chunk" and payload["data"]["text"] == round1
    )
    round2_chunk_index = next(
        index
        for index, payload in enumerate(payloads)
        if payload["type"] == "chunk" and payload["data"]["text"] == round2
    )
    demote_index = next(index for index, payload in enumerate(payloads) if payload["type"] == "chunk:demote")
    assert round1_chunk_index < demote_index < round2_chunk_index

    # 收尾轮已流式，不再触发整段兜底重复发送（round2 只出现一个 chunk 帧）
    final_round_frames = [
        payload for payload in payloads if payload["type"] == "chunk" and payload["data"]["text"] == round2
    ]
    assert len(final_round_frames) == 1


def test_tool_only_run_falls_back_to_full_content_after_demote(monkeypatch):
    """全部正文都被降级时（无收尾轮文本），兜底发送完整内容，避免用户看到空回复。"""
    narration = "先查今天日期。"

    async def execute(*_args, progress_callback=None, **_kwargs):
        await progress_callback({"type": "model", "phase": "started", "status": "running", "detail": {"attempt": 1}})
        await progress_callback(
            {"type": "model", "phase": "streaming", "status": "running", "detail": {"delta": narration}}
        )
        await progress_callback(
            {
                "type": "model",
                "phase": "completed",
                "status": "succeeded",
                "detail": {"attempt": 1, "tool_calls": ["web_search"]},
            }
        )
        return _response(status="succeeded")

    payloads = _stream_payloads(execute, monkeypatch)
    demotes = [payload for payload in payloads if payload["type"] == "chunk:demote"]

    assert len(demotes) == 1
    assert demotes[0]["data"]["chars"] == len(narration)
    # 兜底：result.content（"完成"）被完整补发
    fallback_text = "".join(payload["data"]["text"] for payload in payloads if payload["type"] == "chunk")
    assert fallback_text == narration + "完成"
