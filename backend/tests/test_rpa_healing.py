from __future__ import annotations

import pytest

from app.core.agent.rpa_healing import healing_commands
from app.core.agent.subagent import _is_effective_tool_failure
from app.core.agent.tools import web_retrieval
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.core.agent.tools.web_retrieval import BrowserTaskInput, _run_browser_task


def test_healing_router_returns_bounded_deterministic_recovery() -> None:
    assert healing_commands("stale_ref", attempt=1, has_write_actions=False) == [{"action": "snapshot"}]
    assert healing_commands("page_not_ready", attempt=1, has_write_actions=False) == [
        {"action": "wait_load", "state": "networkidle"},
        {"action": "snapshot"},
    ]


def test_healing_router_never_replays_writes_or_retries_forever() -> None:
    assert healing_commands("element_not_found", attempt=1, has_write_actions=True) == []
    assert healing_commands("element_not_found", attempt=2, has_write_actions=False) == []
    assert healing_commands("site_blocked", attempt=1, has_write_actions=False) == []


def test_browser_task_input_infers_url_from_first_goto() -> None:
    payload = BrowserTaskInput.model_validate({
        "objective": "读取分析页",
        "steps": [{"action": "goto", "url": "https://example.com/analysis"}],
    })
    assert payload.url == "https://example.com/analysis"


def test_bounded_healing_counts_toward_rpa_failure_guard() -> None:
    result = AgentToolExecutionResult(
        ok=True,
        summary="已恢复观察",
        data={"status": "partial", "reasonCode": "rpa_bounded_healing_completed"},
    )
    assert _is_effective_tool_failure("run_browser_task", result) is True


@pytest.mark.asyncio
async def test_browser_task_executes_one_recovery_and_preserves_session(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()

    async def fake_create(url, *, actor_user_id, workspace_id):
        web_retrieval._HOSTED_RPA_SESSIONS["steel-heal"] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-heal/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": "steel-heal", "liveViewUrl": "http://viewer"}

    calls = []

    class FakeWorker:
        async def run(self, **kwargs):
            calls.append(kwargs["commands"])
            if len(calls) == 1:
                return {
                    "runId": kwargs["run_id"],
                    "status": "failed",
                    "steps": [{"action": "click", "ok": False, "failureCode": "stale_ref", "stderr": "stale_ref"}],
                }
            return {
                "runId": kwargs["run_id"],
                "status": "succeeded",
                "steps": [{"action": "snapshot", "ok": True, "snapshotId": "snap-new", "stdout": "button @e4"}],
            }

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)
    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    result = await _run_browser_task(
        {
            "url": "https://example.com",
            "objective": "点击详情",
            "steps": [{"action": "click", "selector": "@e1", "snapshotId": "snap-old"}],
            "actor_user_id": "heal-user",
            "workspace_id": "heal-workspace",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "partial"
    assert result.data["reasonCode"] == "rpa_bounded_healing_completed"
    assert result.data["healing"]["maxAttempts"] == 1
    assert calls[1] == [{"action": "snapshot"}]
    assert "steel-heal" in web_retrieval._HOSTED_RPA_SESSIONS


@pytest.mark.asyncio
async def test_navigation_rejection_is_nonfatal_and_preserves_login_session(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()

    async def fake_create(url, *, actor_user_id, workspace_id):
        web_retrieval._HOSTED_RPA_SESSIONS["steel-navigation"] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-navigation/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": "steel-navigation", "liveViewUrl": "http://viewer"}

    class FakeWorker:
        async def run(self, **kwargs):
            return {
                "runId": kwargs["run_id"],
                "status": "failed",
                "steps": [
                    {
                        "action": "open",
                        "ok": False,
                        "failureCode": "navigation_changed",
                        "stderr": "navigation_domain_not_allowed",
                    }
                ],
            }

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)
    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    result = await _run_browser_task(
        {
            "url": "https://example.com",
            "objective": "进入分析页",
            "steps": [{"action": "goto", "url": "https://example.com/analysis"}],
            "actor_user_id": "navigation-user",
            "workspace_id": "navigation-workspace",
        },
        None,
    )
    assert result.ok is False
    assert result.data["failureCode"] == "navigation_changed"
    assert result.data["sessionReleased"] is False
    assert result.data["browserSessionId"] == "steel-navigation"
    assert "steel-navigation" in web_retrieval._HOSTED_RPA_SESSIONS
