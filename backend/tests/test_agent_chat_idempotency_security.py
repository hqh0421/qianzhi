
"""Security regression for Chat replay-key handling; no real model or auth."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient

from app.api.v1 import agent
from app.api.v1.identity import WorkspaceContext
from app.schemas.agent_chat import AgentChatRequest
from app.services import agent_chat_service


def _must_not_execute(*args, **kwargs):
    pytest.fail("request reached execution setup")


@pytest.mark.parametrize("endpoint", ["/agents/chat", "/agents/chat/stream"])
@pytest.mark.parametrize("key", ["same-replay-key", ""])
def test_http_replay_keys_fail_closed(endpoint, key, caplog):
    app = FastAPI()

    async def workspace(ws: str = Header(alias="X-Test-Workspace"),
                        actor: str = Header(alias="X-Test-Actor")):
        return WorkspaceContext(
            ws, SimpleNamespace(id=actor),
            role="unknown" if actor == "denied" else "owner",
        )

    async def csrf():
        pass

    app.dependency_overrides[agent.current_workspace_context] = workspace
    app.dependency_overrides[agent.require_csrf_token] = csrf
    app.include_router(agent.router, prefix="/agents")
    with patch.object(agent, "current_workspace_id", _must_not_execute), \
            patch.object(agent.session_factory, "create_session", _must_not_execute), \
            TestClient(app) as client:
        for workspace_id, actor, prompt in [
            ("a", "alice", "first"), ("b", "alice", "first"),
            ("a", "bob", "first"), ("a", "alice", "changed payload"),
            ("a", "denied", "first"),
        ]:
            r = client.post(
                endpoint,
                headers={"X-Idempotency-Key": key, "X-Test-Workspace": workspace_id,
                         "X-Test-Actor": actor},
                json={"surface": "workspace_agent", "prompt": prompt},
            )
            if actor == "denied":
                assert r.status_code == 403
            else:
                assert r.status_code == 400
                assert r.headers["content-type"].startswith("application/json")
                assert r.json()["detail"]["code"] == "chat_idempotency_unsupported"
                assert r.json()["detail"]["retryable"] is False
    if key:
        assert key not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["same-replay-key", ""])
async def test_direct_chat_replay_rejects_before_branch_resolution(monkeypatch, key):
    monkeypatch.setattr(agent_chat_service, "resolve_agent_branch", _must_not_execute)
    with pytest.raises(ValueError, match="chat_idempotency_unsupported"):
        await agent_chat_service.execute_agent_chat(
            None, AgentChatRequest(surface="workspace_agent", prompt="synthetic"),
            idempotency_key=key, trusted_actor_id="alice",
        )

