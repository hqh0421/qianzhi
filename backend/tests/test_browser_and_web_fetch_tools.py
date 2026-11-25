from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("BROWSER_USE_CONFIG_DIR", str(Path(__file__).resolve().parent / ".browseruse"))

import browser_use
import browser_use.browser
import httpx
import pytest

from app.core.agent.tools import browser as browser_tools
from app.core.agent.tools import dynamic_web, web_retrieval
from app.core.agent.tools.dynamic_web import (
    _browser_network_discover,
    _classify_browser_error,
    _extract_bootstrap_api_hints,
    _extract_site_search_config,
    _redact_url,
    _sanitize_post_data,
    _web_api_fetch,
    _web_site_search,
)
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.core.agent.tools.web_fetch import (
    _analyze_static_content,
    _clean_html_text,
    _content_quality_metrics,
    _extract_structured_content,
    _looks_like_javascript_shell,
    _score_fetch_quality,
    _split_markdown_sections,
    _web_fetch,
)
from app.core.agent.tools.web_retrieval import (
    BrowserWorkflowStep,
    _browser_workflow_run,
    _cancel_browser_task,
    _create_hosted_login_session,
    _execute_workflow_step,
    _run_browser_task,
    _save_public_download,
    _web_retrieve,
)


@pytest.mark.asyncio
async def test_hosted_login_session_is_disabled_without_runner(monkeypatch) -> None:
    monkeypatch.delenv("STEEL_BROWSER_URL", raising=False)
    assert await _create_hosted_login_session("https://example.com/login") is None


@pytest.mark.asyncio
async def test_run_browser_task_does_not_misread_negated_write_terms(monkeypatch) -> None:
    async def fake_run(payload, _session):
        assert "不执行任何登录或提交操作" in payload["task"]
        return AgentToolExecutionResult(ok=True, summary="done", data={"result": "login page"})

    monkeypatch.setattr(web_retrieval, "_browser_use_run_task", fake_run)
    result = await _run_browser_task(
        {"url": "https://example.com", "objective": "打开登录页，不执行任何登录或提交操作"},
        None,
    )

    assert result.ok is True
    assert result.data["readOnly"] is True


@pytest.mark.asyncio
async def test_run_browser_task_uses_browser_use_for_semantic_goal(monkeypatch) -> None:
    async def fake_run(payload, _session):
        assert "只执行只读浏览任务" in payload["task"]
        assert payload["allowed_domains"] == ["example.com"]
        return AgentToolExecutionResult(ok=True, summary="done", data={"result": "three rows"})

    monkeypatch.setattr(web_retrieval, "_browser_use_run_task", fake_run)
    result = await _run_browser_task(
        {"url": "https://example.com", "objective": "筛选并提取前三条", "max_steps": 4},
        None,
    )

    assert result.ok is True
    assert result.data["engine"] == "browser_use"
    assert result.data["readOnly"] is True


@pytest.mark.asyncio
async def test_run_browser_task_requests_login_without_marking_whole_task_failed(monkeypatch) -> None:
    monkeypatch.delenv("STEEL_BROWSER_URL", raising=False)
    async def fake_run(_payload, _session):
        return AgentToolExecutionResult(
            ok=False,
            summary="请先登录后继续",
            errors=["login required"],
        )

    monkeypatch.setattr(web_retrieval, "_browser_use_run_task", fake_run)
    result = await _run_browser_task(
        {"url": "https://example.com/account", "objective": "读取我的订单"},
        None,
    )

    assert result.ok is True
    assert result.data["status"] == "waiting_login"
    assert result.data["requiresUserAction"] is True
    assert result.data["targetOrigin"] == "https://example.com"


@pytest.mark.asyncio
async def test_run_browser_task_uses_agent_browser_worker_and_keeps_partial_session(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()

    async def fake_create(url, *, actor_user_id, workspace_id):
        web_retrieval._HOSTED_RPA_SESSIONS["steel-1"] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-1/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": "steel-1", "liveViewUrl": "http://viewer"}

    class FakeWorker:
        async def run(self, **kwargs):
            assert kwargs["commands"] == [
                {"action": "open", "url": "https://example.com"},
                {"action": "snapshot"},
                {"action": "screenshot"},
            ]
            return {"runId": kwargs["run_id"], "status": "succeeded", "steps": [{"stdout": "button @e1 More"}]}

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)
    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    result = await _run_browser_task(
        {
            "url": "https://example.com",
            "objective": "查看详情",
            "actor_user_id": "user-1",
            "workspace_id": "workspace-1",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "partial"
    assert result.data["engine"] == "agent_browser"
    assert result.data["browserSessionId"] == "steel-1"
    assert result.data["sessionReleased"] is False


@pytest.mark.asyncio
async def test_active_hosted_session_refreshes_control_plane_registry_lease(monkeypatch) -> None:
    monkeypatch.setenv("RPA_SESSION_STORE", "memory")
    monkeypatch.setenv("RPA_SESSION_IDLE_SECONDS", "1800")
    monkeypatch.setenv("STEEL_SESSION_MAX_LIFETIME_MS", "86400000")
    monkeypatch.setattr(web_retrieval, "monotonic", lambda: 10_000.0)
    session_data = {"conversationId": "conversation-sliding", "expiresAt": 10_001.0}

    await web_retrieval._touch_hosted_session("steel-sliding", session_data)

    assert session_data["expiresAt"] == 96_400.0
    assert web_retrieval._HOSTED_RPA_SESSIONS["steel-sliding"] is session_data


@pytest.mark.asyncio
async def test_scoped_session_reuses_login_across_conversations_and_isolates_users(monkeypatch) -> None:
    monkeypatch.setenv("RPA_SESSION_STORE", "memory")
    web_retrieval._HOSTED_RPA_SESSIONS.clear()
    session_data = {
        "workspaceId": "workspace-1",
        "actorUserId": "user-1",
        "conversationId": "old-conversation",
        "targetUrl": "https://example.com/account",
        "expiresAt": float("inf"),
    }
    web_retrieval._HOSTED_RPA_SESSIONS["steel-scoped"] = session_data

    found = await web_retrieval._find_scoped_session(
        workspace_id="workspace-1", actor_user_id="user-1", origin="https://example.com"
    )
    other_user = await web_retrieval._find_scoped_session(
        workspace_id="workspace-1", actor_user_id="user-2", origin="https://example.com"
    )
    other_origin = await web_retrieval._find_scoped_session(
        workspace_id="workspace-1", actor_user_id="user-1", origin="https://other.example"
    )

    assert found == ("steel-scoped", session_data)
    assert other_user is None
    assert other_origin is None


@pytest.mark.asyncio
async def test_agent_browser_timeout_releases_steel_session(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()
    released = []

    async def fake_create(url, *, actor_user_id, workspace_id):
        web_retrieval._HOSTED_RPA_SESSIONS["steel-timeout"] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-timeout/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": "steel-timeout", "liveViewUrl": "http://viewer"}

    class FakeWorker:
        async def run(self, **kwargs):
            return {
                "runId": kwargs["run_id"],
                "status": "failed",
                "steps": [{"action": "open", "ok": False, "timedOut": True, "stderr": "command_timeout"}],
            }

    async def fake_release(session_id):
        released.append(session_id)
        web_retrieval._HOSTED_RPA_SESSIONS.pop(session_id, None)

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)
    monkeypatch.setattr(web_retrieval, "_release_hosted_session", fake_release)
    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    result = await _run_browser_task(
        {
            "url": "https://example.com/slow",
            "objective": "读取页面",
            "actor_user_id": "timeout-user",
            "workspace_id": "timeout-workspace",
        },
        None,
    )
    assert result.ok is False
    assert result.data["status"] == "timed_out"
    assert result.data["reasonCode"] == "rpa_worker_timeout"
    assert result.data["sessionReleased"] is True
    assert released == ["steel-timeout"]
    assert "steel-timeout" not in web_retrieval._HOSTED_RPA_SESSIONS


@pytest.mark.asyncio
async def test_agent_browser_reports_target_site_unreachable_without_platform_failure(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()
    released = []

    async def fake_create(url, *, actor_user_id, workspace_id):
        web_retrieval._HOSTED_RPA_SESSIONS["steel-network"] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-network/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": "steel-network", "liveViewUrl": "http://viewer"}

    class FakeWorker:
        async def run(self, **kwargs):
            return {
                "runId": kwargs["run_id"],
                "status": "failed",
                "steps": [{"action": "open", "ok": False, "stderr": "net::ERR_CONNECTION_CLOSED"}],
            }

    async def fake_release(session_id):
        released.append(session_id)
        web_retrieval._HOSTED_RPA_SESSIONS.pop(session_id, None)

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)
    monkeypatch.setattr(web_retrieval, "_release_hosted_session", fake_release)
    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    result = await _run_browser_task(
        {
            "url": "https://mp.weixin.qq.com/",
            "objective": "打开登录页",
            "actor_user_id": "network-user",
            "workspace_id": "network-workspace",
        },
        None,
    )
    assert result.ok is False
    assert result.data["reasonCode"] == "target_site_unreachable"
    assert "目标网站" in result.summary
    assert "云端浏览器执行失败" not in result.summary
    assert released == ["steel-network"]


@pytest.mark.asyncio
async def test_agent_browser_login_waits_and_resumes_same_steel_session(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()
    calls = []

    async def fake_create(url, *, actor_user_id, workspace_id):
        web_retrieval._HOSTED_RPA_SESSIONS["steel-login"] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-login/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": "steel-login", "liveViewUrl": "http://viewer"}

    class FakeWorker:
        async def run(self, **kwargs):
            calls.append((kwargs["browser_session_id"], kwargs["commands"]))
            text = "link @e1 Sign in" if len(calls) == 1 else "heading Account dashboard"
            return {"runId": kwargs["run_id"], "status": "succeeded", "steps": [{"stdout": text}]}

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)
    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    first = await _run_browser_task(
        {
            "url": "https://example.com/account",
            "objective": "读取账户信息",
            "actor_user_id": "login-user",
            "workspace_id": "login-workspace",
        },
        None,
    )
    assert first.data["status"] == "waiting_login"
    assert first.data["browserSessionId"] == "steel-login"

    resumed = await _run_browser_task(
        {
            "url": "https://example.com/account",
            "objective": "已登录，继续读取账户信息",
            "browser_session_id": "steel-login",
            "actor_user_id": "login-user",
            "workspace_id": "login-workspace",
        },
        None,
    )
    assert resumed.data["status"] == "partial"
    assert resumed.data["browserSessionId"] == "steel-login"
    assert calls[0][0] == calls[1][0] == "steel-login"
    assert calls[1][1] == [{"action": "snapshot"}, {"action": "screenshot"}]


@pytest.mark.asyncio
async def test_agent_browser_recovers_active_session_from_conversation(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setenv("RPA_SESSION_STORE", "memory")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()
    web_retrieval._HOSTED_RPA_SESSIONS["steel-conversation"] = {
        "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
        "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-conversation/player",
        "actorUserId": "conversation-user",
        "workspaceId": "conversation-workspace",
        "conversationId": "conversation-1",
        "targetUrl": "https://example.com/account",
        "expiresAt": float("inf"),
    }

    class FakeWorker:
        async def run(self, **kwargs):
            assert kwargs["browser_session_id"] == "steel-conversation"
            assert kwargs["commands"] == [{"action": "snapshot"}, {"action": "screenshot"}]
            return {"runId": kwargs["run_id"], "status": "succeeded", "steps": [{"stdout": "dashboard"}]}

    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    result = await _run_browser_task(
        {
            "url": "https://example.com/account",
            "objective": "登录后继续读取",
            "actor_user_id": "conversation-user",
            "workspace_id": "conversation-workspace",
            "conversation_id": "conversation-1",
        },
        None,
    )
    assert result.ok is True
    assert result.data["browserSessionId"] == "steel-conversation"
    assert result.data["status"] == "partial"


@pytest.mark.asyncio
async def test_run_browser_task_resumes_and_keeps_login_after_extract(monkeypatch) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS["steel-2"] = {
        "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
        "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-2/player",
        "actorUserId": "user-2",
        "workspaceId": "workspace-2",
        "targetUrl": "https://example.com",
        "expiresAt": float("inf"),
    }
    released = []

    class FakeWorker:
        async def run(self, **kwargs):
            assert kwargs["browser_session_id"] == "steel-2"
            if kwargs["commands"] == [{"action": "close"}]:
                return {"runId": kwargs["run_id"], "status": "succeeded", "steps": []}
            assert kwargs["commands"] == [{"action": "snapshot"}, {"action": "screenshot"}]
            return {"runId": kwargs["run_id"], "status": "succeeded", "steps": [{"stdout": "page content"}]}

    async def fake_release(session_id):
        released.append(session_id)
        web_retrieval._HOSTED_RPA_SESSIONS.pop(session_id, None)

    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    monkeypatch.setattr(web_retrieval, "_release_hosted_session", fake_release)
    result = await _run_browser_task(
        {
            "url": "https://example.com",
            "objective": "提取当前页面",
            "steps": [{"action": "extract"}],
            "browser_session_id": "steel-2",
            "actor_user_id": "user-2",
            "workspace_id": "workspace-2",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "succeeded"
    assert result.data["sessionReleased"] is False
    assert result.data["browserSessionId"] == "steel-2"
    assert released == []


@pytest.mark.asyncio
async def test_cancel_browser_task_closes_owned_session(monkeypatch) -> None:
    web_retrieval._HOSTED_RPA_SESSIONS["steel-cancel"] = {
        "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
        "liveViewUrl": "http://127.0.0.1:18300/v1/sessions/steel-cancel/player",
        "actorUserId": "user-cancel",
        "workspaceId": "workspace-cancel",
        "targetUrl": "https://example.com",
        "expiresAt": float("inf"),
    }
    calls = []

    class FakeWorker:
        async def run(self, **kwargs):
            calls.append(kwargs["commands"])
            return {"runId": kwargs["run_id"], "status": "succeeded", "steps": []}

    async def fake_release(session_id):
        web_retrieval._HOSTED_RPA_SESSIONS.pop(session_id, None)

    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    monkeypatch.setattr(web_retrieval, "_release_hosted_session", fake_release)
    result = await _cancel_browser_task(
        {
            "browser_session_id": "steel-cancel",
            "actor_user_id": "user-cancel",
            "workspace_id": "workspace-cancel",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "cancelled"
    assert result.data["sessionReleased"] is True
    assert calls == [[{"action": "close"}]]


@pytest.fixture(autouse=True)
def clear_site_search_adapter_cache():
    dynamic_web._clear_site_search_adapter_cache()
    yield
    dynamic_web._clear_site_search_adapter_cache()


class _FakeBrowser:
    instances: list["_FakeBrowser"] = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.events: list[tuple[str, str | None]] = []
        self.__class__.instances.append(self)

    async def start(self):
        self.events.append(("start", None))

    async def navigate_to(self, url: str):
        self.events.append(("navigate", url))

    async def close(self):
        self.events.append(("close", None))


class _FakeHistory:
    history = [object()]

    def final_result(self):
        return "公告列表"

    def errors(self):
        return []


class _FakeAgent:
    created: list["_FakeAgent"] = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.__class__.created.append(self)

    async def run(self, *, max_steps: int):
        self.max_steps = max_steps
        return _FakeHistory()


@pytest.mark.asyncio
async def test_browser_task_navigates_directly_without_legacy_initial_actions(monkeypatch) -> None:
    _FakeBrowser.instances.clear()
    _FakeAgent.created.clear()

    async def fake_create_llm(model, session):
        return object(), "configured-model"

    monkeypatch.setattr(browser_tools, "_create_llm", fake_create_llm)
    monkeypatch.setattr(browser_use.browser, "BrowserSession", _FakeBrowser)
    monkeypatch.setattr(browser_use, "Agent", _FakeAgent)
    monkeypatch.delenv("BROWSER_PROXY_SERVER", raising=False)
    monkeypatch.delenv("BROWSER_USE_PROXY_SERVER", raising=False)

    result = await browser_tools._browser_use_run_task(
        {"task": "提取当前页面公告", "url": "https://example.gov.cn/list", "max_steps": 4},
        session=None,
    )

    assert result.ok is True
    assert _FakeBrowser.instances[0].events == [
        ("start", None),
        ("navigate", "https://example.gov.cn/list"),
        ("close", None),
    ]
    assert "initial_actions" not in _FakeAgent.created[0].kwargs
    assert "当前浏览器已打开 https://example.gov.cn/list" in _FakeAgent.created[0].kwargs["task"]
    assert "--no-proxy-server" in _FakeBrowser.instances[0].kwargs["args"]


@pytest.mark.asyncio
async def test_web_retrieve_keeps_public_search_on_simple_path(monkeypatch) -> None:
    async def fake_web_search(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="搜索完成",
            data={
                "results": [{"title": "公告", "url": "https://example.gov.cn/a"}],
                "quality": {"level": "high"},
            },
        )

    async def fail_complex_path(*args, **kwargs):
        raise AssertionError("simple result must not start the complex path")

    monkeypatch.setattr(web_retrieval, "_web_search", fake_web_search)
    monkeypatch.setattr(web_retrieval, "_run_complex_path", fail_complex_path)

    result = await _web_retrieve(
        {
            "query": "浙江采购公告",
            "mode": "auto",
            "intent": "search",
            "timeout_seconds": 30,
        },
        None,
    )

    assert result.ok is True
    assert result.data["route"]["selectedRoute"] == "simple"
    assert result.data["route"]["reasonCode"] == "simple_quality_sufficient"
    assert [call["name"] for call in result.data["toolCalls"]] == ["web_search"]


@pytest.mark.asyncio
async def test_web_retrieve_upgrades_javascript_shell_once_and_replays_public_api(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="JavaScript shell",
            data={
                "url": payload["url"],
                "requiresBrowser": True,
                "quality": {"level": "low", "requiresBrowser": True},
            },
        )

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="discovered",
            data={
                "url": payload["url"],
                "candidateApis": [
                    {
                        "url": "https://example.gov.cn/api/notices",
                        "method": "POST",
                        "headers": {"content-type": "application/json"},
                        "postData": {"page": 1},
                        "sameOrigin": True,
                    }
                ],
                "quality": {"level": "low", "candidateApiCount": 1},
            },
        )

    api_calls = 0

    async def fake_api_fetch(payload, session):
        nonlocal api_calls
        api_calls += 1
        return AgentToolExecutionResult(
            ok=True,
            summary="api ok",
            data={
                "url": payload["url"],
                "json": {"items": [{"title": "采购公告"}]},
                "quality": {"level": "high"},
            },
        )

    async def fail_ai_fallback(payload, session):
        raise AssertionError("public API success must not call Browser Use")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fake_api_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fail_ai_fallback)

    result = await _web_retrieve(
        {
            "url": "https://example.gov.cn/list",
            "mode": "auto",
            "intent": "read",
            "timeout_seconds": 30,
        },
        None,
    )

    assert result.ok is True
    assert result.data["route"]["selectedRoute"] == "rpa"
    assert result.data["route"]["reasonCode"] == "javascript_render_required"
    assert result.data["route"]["outcomeCode"] == "public_api_discovered"
    assert result.data["route"]["escalated"] is True
    assert result.data["route"]["attempt"] == 2
    assert api_calls == 1
    assert [call["name"] for call in result.data["toolCalls"]] == [
        "web_fetch",
        "browser_network_discover",
        "web_api_fetch",
    ]


@pytest.mark.asyncio
async def test_web_retrieve_simple_mode_never_starts_browser(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=False,
            summary="JavaScript shell",
            data={
                "requiresBrowser": True,
                "quality": {"level": "low", "requiresBrowser": True},
            },
        )

    async def fail_complex_path(*args, **kwargs):
        raise AssertionError("simple mode must never start a browser")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_run_complex_path", fail_complex_path)

    result = await _web_retrieve(
        {
            "url": "https://example.gov.cn/list",
            "mode": "simple",
            "intent": "read",
            "timeout_seconds": 30,
        },
        None,
    )

    assert result.ok is False
    assert result.data["route"]["selectedRoute"] == "simple"
    assert result.data["route"]["escalated"] is False
    assert [call["name"] for call in result.data["toolCalls"]] == ["web_fetch"]


@pytest.mark.asyncio
async def test_web_retrieve_does_not_treat_http_failure_as_rpa_signal(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=False,
            summary="web_fetch 请求失败：HTTP 429",
            data={"statusCode": 429, "quality": {"level": "low"}},
        )

    async def fail_complex_path(*args, **kwargs):
        raise AssertionError("HTTP 429 must not be bypassed with RPA")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_run_complex_path", fail_complex_path)

    result = await _web_retrieve(
        {
            "url": "https://example.gov.cn/list",
            "mode": "auto",
            "intent": "read",
            "timeout_seconds": 30,
        },
        None,
    )

    assert result.ok is False
    assert result.data["route"]["selectedRoute"] == "simple"
    assert result.data["route"]["reasonCode"] == "simple_path_failed"
    assert result.data["route"]["escalated"] is False


@pytest.mark.asyncio
async def test_web_fetch_returns_structured_recoverable_connect_timeout(monkeypatch) -> None:
    class TimeoutClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        def stream(self, method, url):
            raise httpx.ConnectTimeout("", request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: TimeoutClient())

    result = await _web_fetch({"url": "https://unreachable.example/page"}, None)

    assert result.ok is False
    # 10/W1 稳定契约：summary 收敛为原因码模板；超时类口径升级 retry_later
    assert result.summary == "连接目标站点超时"
    assert result.errors == ["connect_timeout"]
    assert result.data["errorCode"] == "connect_timeout"
    assert result.data["stage"] == "dns_connect"
    assert result.data["recoverable"] is True
    assert result.data["outcome"] == "retry_later"


@pytest.mark.asyncio
async def test_web_retrieve_stops_quickly_for_unreachable_source(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=False,
            summary="无法连接目标站点，已跳过此来源",
            data={
                "url": payload["url"],
                "errorCode": "connect_error",
                "recoverable": True,
                "outcome": "source_skipped",
            },
            errors=["connect_error"],
        )

    async def fail_complex_path(*args, **kwargs):
        raise AssertionError("unreachable source must not spend more budget on browser fallback")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_run_complex_path", fail_complex_path)

    result = await _web_retrieve(
        {
            "url": "https://unreachable.example/page",
            "mode": "auto",
            "intent": "read",
            "timeout_seconds": 60,
        },
        None,
    )

    assert result.ok is False
    assert result.data["route"]["selectedRoute"] == "stop"
    assert result.data["route"]["reasonCode"] == "source_unreachable"
    assert result.data["recoverable"] is True
    assert result.data["outcome"] == "source_skipped"
    assert result.data["toolCalls"][0]["arguments"]["timeout_seconds"] == 15


@pytest.mark.asyncio
async def test_web_retrieve_stops_on_access_control_without_browser_fallback(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=False,
            summary="web_fetch 请求失败：HTTP 403",
            data={"statusCode": 403, "quality": {"level": "low"}},
        )

    async def fail_complex_path(*args, **kwargs):
        raise AssertionError("access controls must not be bypassed with RPA")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_run_complex_path", fail_complex_path)

    result = await _web_retrieve(
        {
            "url": "https://example.gov.cn/private",
            "mode": "auto",
            "intent": "read",
            "timeout_seconds": 30,
        },
        None,
    )

    assert result.ok is False
    assert result.data["route"]["selectedRoute"] == "stop"
    assert result.data["route"]["reasonCode"] == "access_control_blocked"


@pytest.mark.asyncio
async def test_web_retrieve_upgrades_missing_site_adapter_to_rendered_dom_once(monkeypatch) -> None:
    async def fake_site_search(payload, session):
        return AgentToolExecutionResult(
            ok=False,
            summary="未发现公开站内搜索配置",
            data={"quality": {"level": "low", "reason": "search_adapter_not_found"}},
        )

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="已读取渲染正文",
            data={
                "url": payload["url"],
                "text": "公开公告列表",
                "quality": {"level": "medium", "browserRequired": True},
                "candidateApis": [],
            },
        )

    async def fail_ai_fallback(payload, session):
        raise AssertionError("rendered DOM success must not call Browser Use")

    monkeypatch.setattr(web_retrieval, "_web_site_search", fake_site_search)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fail_ai_fallback)

    result = await _web_retrieve(
        {
            "url": "https://example.gov.cn/",
            "query": "采购公告",
            "mode": "auto",
            "intent": "site_search",
            "timeout_seconds": 30,
        },
        None,
    )

    assert result.ok is True
    assert result.data["route"]["selectedRoute"] == "rpa"
    assert result.data["route"]["reasonCode"] == "search_adapter_not_found"
    assert result.data["route"]["escalated"] is True
    assert [call["name"] for call in result.data["toolCalls"]] == [
        "web_site_search",
        "browser_network_discover",
    ]


class _FakeRpaLocator:
    def __init__(self, *, text: str = "公开公告", element_type: str = ""):
        self.first = self
        self.text = text
        self.element_type = element_type
        self.filled = ""
        self.selected = ""
        self.clicked = 0

    async def get_attribute(self, name: str):
        return self.element_type if name == "type" else None

    async def inner_text(self, *, timeout: int):
        return self.text

    async def wait_for(self, **kwargs):
        return None

    async def click(self, **kwargs):
        self.clicked += 1

    async def fill(self, value: str, **kwargs):
        self.filled = value

    async def select_option(self, value: str, **kwargs):
        self.selected = value


class _FakeRpaMouse:
    async def wheel(self, x: int, y: int):
        self.last_wheel = (x, y)


class _FakeRpaPage:
    def __init__(self):
        self.url = "https://example.gov.cn/list"
        self.mouse = _FakeRpaMouse()
        self.closed = False
        self.locators = {
            "#query": _FakeRpaLocator(),
            "#result": _FakeRpaLocator(text="公告一\n公告二"),
            "#submit": _FakeRpaLocator(text="提交", element_type="submit"),
        }

    def locator(self, selector: str):
        return self.locators[selector]

    async def wait_for_timeout(self, value: int):
        return None

    async def goto(self, url: str, **kwargs):
        self.url = url

    async def title(self):
        return "公告列表"

    async def close(self):
        self.closed = True


class _FakeTracing:
    async def stop(self, **kwargs):
        self.stopped = True


class _FakeRpaContext:
    def __init__(self, page: _FakeRpaPage):
        self.pages = [page]
        self.tracing = _FakeTracing()
        self.closed = False

    async def close(self):
        self.closed = True


class _FakeClosable:
    def __init__(self):
        self.closed = False

    async def close(self):
        self.closed = True

    async def stop(self):
        self.closed = True


@pytest.mark.asyncio
async def test_browser_workflow_extracts_and_closes_all_resources(monkeypatch) -> None:
    page = _FakeRpaPage()
    context = _FakeRpaContext(page)
    browser = _FakeClosable()
    playwright = _FakeClosable()

    async def fake_open_resources(url: str, *, capture_trace: bool):
        return web_retrieval._RpaResources(
            playwright=playwright,
            browser=browser,
            context=context,
            page=page,
            blocked_urls=[],
            executable=None,
        )

    monkeypatch.setattr(web_retrieval, "_open_rpa_resources", fake_open_resources)
    monkeypatch.setattr(web_retrieval, "_validate_public_http_url", lambda url: (True, ""))

    result = await _browser_workflow_run(
        {
            "url": "https://example.gov.cn/list",
            "steps": [
                {"action": "fill_search", "selector": "#query", "value": "医疗设备", "wait_ms": 0},
                {"action": "extract", "selector": "#result", "max_chars": 1000, "wait_ms": 0},
            ],
            "timeout_seconds": 30,
            "action_timeout_seconds": 5,
        },
        None,
    )

    assert result.ok is True
    assert page.locators["#query"].filled == "医疗设备"
    assert result.data["extracts"][0]["text"] == "公告一\n公告二"
    assert all("医疗设备" not in json.dumps(step, ensure_ascii=False) for step in result.data["steps"])
    assert page.closed is True
    assert context.closed is True
    assert browser.closed is True
    assert playwright.closed is True


@pytest.mark.asyncio
async def test_browser_workflow_rejects_write_control_and_cross_origin_navigation() -> None:
    page = _FakeRpaPage()
    resources = web_retrieval._RpaResources(
        playwright=None,
        browser=None,
        context=_FakeRpaContext(page),
        page=page,
        blocked_urls=[],
        executable=None,
    )

    with pytest.raises(ValueError, match="写入|不可逆"):
        await _execute_workflow_step(
            resources,
            {"action": "click", "selector": "#submit", "wait_ms": 0},
            allowed_origin="https://example.gov.cn",
            action_timeout_ms=5000,
        )

    with pytest.raises(ValueError, match="同源|跨源"):
        await _execute_workflow_step(
            resources,
            {"action": "goto", "url": "https://other.example/path", "wait_ms": 0},
            allowed_origin="https://example.gov.cn",
            action_timeout_ms=5000,
        )


@pytest.mark.asyncio
async def test_browser_workflow_failure_still_closes_all_resources(monkeypatch) -> None:
    page = _FakeRpaPage()
    context = _FakeRpaContext(page)
    browser = _FakeClosable()
    playwright = _FakeClosable()

    async def fake_open_resources(url: str, *, capture_trace: bool):
        return web_retrieval._RpaResources(
            playwright=playwright,
            browser=browser,
            context=context,
            page=page,
            blocked_urls=[],
            executable=None,
        )

    monkeypatch.setattr(web_retrieval, "_open_rpa_resources", fake_open_resources)

    result = await _browser_workflow_run(
        {
            "url": "https://example.gov.cn/list",
            "steps": [{"action": "click", "selector": "#submit", "wait_ms": 0}],
            "timeout_seconds": 30,
            "action_timeout_seconds": 5,
        },
        None,
    )

    assert result.ok is False
    assert result.data["steps"][0]["status"] == "failed"
    assert page.closed is True
    assert context.closed is True
    assert browser.closed is True
    assert playwright.closed is True


@pytest.mark.asyncio
async def test_browser_workflow_cancellation_closes_all_resources(monkeypatch) -> None:
    page = _FakeRpaPage()
    context = _FakeRpaContext(page)
    browser = _FakeClosable()
    playwright = _FakeClosable()

    async def fake_open_resources(url: str, *, capture_trace: bool):
        return web_retrieval._RpaResources(
            playwright=playwright,
            browser=browser,
            context=context,
            page=page,
            blocked_urls=[],
            executable=None,
        )

    async def cancel_step(*args, **kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(web_retrieval, "_open_rpa_resources", fake_open_resources)
    monkeypatch.setattr(web_retrieval, "_execute_workflow_step", cancel_step)

    with pytest.raises(asyncio.CancelledError):
        await _browser_workflow_run(
            {
                "url": "https://example.gov.cn/list",
                "steps": [{"action": "extract", "selector": "#result", "wait_ms": 0}],
                "timeout_seconds": 30,
                "action_timeout_seconds": 5,
            },
            None,
        )

    assert page.closed is True
    assert context.closed is True
    assert browser.closed is True
    assert playwright.closed is True


def test_browser_workflow_schema_rejects_unknown_action() -> None:
    with pytest.raises(ValueError, match="Input should be"):
        BrowserWorkflowStep.model_validate({"action": "evaluate", "value": "document.cookie"})


@pytest.mark.asyncio
async def test_browser_workflow_rejects_cross_origin_download_before_save(monkeypatch) -> None:
    class _FakeDownload:
        url = "https://files.example.net/report.pdf"
        suggested_filename = "report.pdf"

        async def save_as(self, path: str):
            raise AssertionError("cross-origin download must be rejected before saving")

    monkeypatch.setattr(web_retrieval, "_validate_public_http_url", lambda url: (True, ""))

    with pytest.raises(ValueError, match="跨源下载"):
        await _save_public_download(_FakeDownload(), allowed_origin="https://example.gov.cn")


def test_javascript_shell_is_reported_as_not_a_successful_static_fetch() -> None:
    markup = """
    <html><head><title>浙江政府采购网</title><script src="/runtime.js"></script>
    <script src="/app.js"></script></head><body><div id="app"></div></body></html>
    """

    title, text = _clean_html_text(markup)
    requires_browser = _looks_like_javascript_shell(markup, text)
    quality = _score_fetch_quality(text, title, javascript_shell=requires_browser)

    assert title == "浙江政府采购网"
    assert requires_browser is True
    assert quality["requiresBrowser"] is True
    assert "javascript_rendering_required" in quality["reasons"]


def test_long_dynamic_template_with_missing_data_requires_browser() -> None:
    markup = """
    <html>
      <head>
        <title>公开数据中心</title>
        <script src="/runtime.js"></script>
        <script src="/vendor.js"></script>
        <script src="/app.js"></script>
        <script>window.app = {load: () => fetch("/api/data")}</script>
      </head>
      <body>
        <main id="app">
          <h1>公开数据中心</h1>
          <p>这里包含大量栏目介绍、使用说明、帮助信息和免责声明。这些模板文字足够长，但不代表页面核心数据已经加载。</p>
          <p>平台还展示产品介绍、客户端下载、常见问题、友情链接和版权声明，这些静态模板同样不代表核心列表已经返回。</p>
          <p>用户可以浏览不同栏目、切换展示方式并查看帮助说明，实际数据需要页面脚本完成异步请求后才能展示。</p>
          <p>页面还包含较长的公共服务说明和操作指引，用于验证不能再用清洗后的总文本长度直接认定数据已经完整。</p>
          <p>栏目一 栏目二 栏目三 新闻中心 帮助中心 联系我们 服务条款 隐私政策</p>
          <p>最新值: - 今开: - 最高: - 最低: - 更新时间: -</p>
          <p>列表数据加载中...</p>
          <p>图表加载中...</p>
          <p>名称 最新值 变化率 - - - - - - - - - - - -</p>
        </main>
      </body>
    </html>
    """

    title, text = _clean_html_text(markup)
    signals = _analyze_static_content(markup, text)
    quality = _score_fetch_quality(
        text,
        title,
        javascript_shell=signals["requiresBrowser"],
        content_signals=signals,
    )

    assert len(text) >= 300
    assert signals["dynamicDataShell"] is True
    assert signals["emptyLabeledValueCount"] >= 4
    assert signals["loadingMarkerCount"] >= 2
    assert quality["level"] == "low"
    assert quality["contentCompleteness"] == "low"
    assert quality["requiresBrowser"] is True
    assert "dynamic_content_incomplete" in quality["reasons"]


def test_long_article_with_scripts_and_incidental_loading_text_is_not_a_dynamic_shell() -> None:
    article_paragraph = (
        "这是一篇完整的技术文章，正文包含背景、方法、验证过程和结论。"
        "作者逐项解释设计依据、测试数据和适用边界，文章内容本身已经由服务器完整返回。"
    )
    article_body = "</p><p>".join([article_paragraph] * 16)
    markup = f"""
    <html>
      <head>
        <title>完整技术文章</title>
        <script src="/analytics.js"></script>
        <script src="/comments.js"></script>
      </head>
      <body>
        <article>
              <h1>完整技术文章</h1>
              <p>作者说明系统启动时可能短暂显示加载中，但这不影响文章正文。</p>
              <p>{article_body}</p>
        </article>
      </body>
    </html>
    """

    title, text = _clean_html_text(markup)
    signals = _analyze_static_content(markup, text)
    quality = _score_fetch_quality(
        text,
        title,
        javascript_shell=signals["requiresBrowser"],
        content_signals=signals,
    )

    assert len(text) >= 1000
    assert signals["loadingMarkerCount"] == 1
    assert signals["requiresBrowser"] is False
    assert quality["level"] == "high"
    assert quality["requiresBrowser"] is False


def test_structured_extraction_removes_navigation_and_preserves_article_metadata() -> None:
    paragraphs = "".join(
        f"<p>Paragraph {index} explains the implementation, evidence, limitations, "
        "and validation results in detail.</p>"
        for index in range(20)
    )
    markup = f"""
    <html><head>
      <title>Platform extraction test</title>
      <meta name="author" content="Qianzhi Engineering">
      <meta property="article:published_time" content="2026-08-11">
    </head><body>
      <nav>Home Products Pricing Login Documentation Community</nav>
      <article><h1>Reliable webpage extraction</h1>{paragraphs}</article>
      <footer>Copyright Privacy Terms Careers Contact</footer>
    </body></html>
    """

    extracted = _extract_structured_content(markup, "https://example.com/article")

    assert extracted["extractionMethod"] == "trafilatura"
    assert "Paragraph 19" in extracted["text"]
    assert "Pricing Login" not in extracted["text"]
    assert extracted["metadata"]["author"] == "Qianzhi Engineering"
    assert extracted["metadata"]["publishedAt"] == "2026-08-11"


def test_quality_downgrades_navigation_heavy_page() -> None:
    main_text = "Useful article text " * 30
    fallback_text = main_text + ("Section link Help Login Category " * 120)
    markup = f"<html><body><nav>{'Section link Help Login Category ' * 120}</nav><main>{main_text}</main></body></html>"
    metrics = _content_quality_metrics(main_text, fallback_text, markup)

    quality = _score_fetch_quality(
        main_text,
        "Portal",
        extraction_metrics=metrics,
    )

    assert quality["level"] != "high"
    assert "weak_main_content" in quality["reasons"] or "navigation_or_link_noise" in quality["reasons"]


def test_markdown_sections_preserve_heading_boundaries() -> None:
    sections = _split_markdown_sections("# Overview\nIntro\n\n## Details\nBody\n\n## Result\nDone")

    assert sections == [
        {"heading": "Overview", "text": "Intro"},
        {"heading": "Details", "text": "Body"},
        {"heading": "Result", "text": "Done"},
    ]


def test_dynamic_discovery_redacts_sensitive_request_metadata() -> None:
    assert _redact_url("https://example.gov.cn/api?page=1&access_token=secret") == (
        "https://example.gov.cn/api?page=1&access_token=%5BREDACTED%5D"
    )
    assert _sanitize_post_data('{"page":1,"password":"secret","nested":{"api_key":"key"}}') == {
        "page": 1,
        "password": "[REDACTED]",
        "nested": {"api_key": "[REDACTED]"},
    }


def test_browser_network_errors_are_classified_for_diagnostics() -> None:
    assert _classify_browser_error("net::ERR_CONNECTION_CLOSED") == "connection_closed"
    assert _classify_browser_error("net::ERR_HTTP2_PROTOCOL_ERROR") == "http2"
    assert _classify_browser_error("Page.goto timeout 10000ms") == "timeout"


def test_browser_proxy_must_be_explicitly_configured(monkeypatch) -> None:
    monkeypatch.delenv("BROWSER_PROXY_SERVER", raising=False)
    monkeypatch.delenv("BROWSER_USE_PROXY_SERVER", raising=False)
    assert "--no-proxy-server" in browser_tools._browser_launch_args()

    monkeypatch.setenv("BROWSER_PROXY_SERVER", "http://proxy.example:8080")
    assert "--no-proxy-server" not in browser_tools._browser_launch_args()
    assert browser_tools._resolve_browser_proxy() == {"server": "http://proxy.example:8080"}


def test_dynamic_discovery_extracts_public_api_hints_from_initial_state() -> None:
    state = {
        "preview": [
            {
                "models": {
                    "componentTitle": "政府采购公告",
                    "articleListInterface": "/portal/searchHome",
                    "showPageSize": 8,
                    "isShowGrow": True,
                    "isShowValid": True,
                    "isShowCount": True,
                    "noticeTabList": [
                        {
                            "tabName": "采购意向公开",
                            "tabCategoryCode": "110-606633",
                            "tabSubsetCodes": "110-600268",
                        }
                    ],
                    "statusParamsList": [
                        {"paramName": "excludeDistrictPrefix", "paramArray": "90,H0"},
                        {"paramName": "isGov", "isTrueOrFalse": True},
                    ],
                }
            }
        ]
    }
    markup = f"<script>window.__INITIAL_STATE__={json.dumps(state)};(function(){{}}());</script>"

    hints = _extract_bootstrap_api_hints(markup, "https://example.gov.cn/")

    assert hints == [
        {
            "url": "https://example.gov.cn/portal/searchHome",
            "method": "POST",
            "resourceType": "bootstrap",
            "headers": {
                "content-type": "application/json",
                "referer": "https://example.gov.cn/",
            },
            "postData": {
                "code": "110-606633",
                "pageSize": 8,
                "subCodes": ["110-600268"],
                "needNewCnt": True,
                "needValidCount": True,
                "needTotal": True,
                "excludeDistrictPrefix": ["90", "H0"],
                "isGov": True,
            },
            "status": None,
            "contentType": "application/json",
            "score": 10,
            "sameOrigin": True,
            "source": "embedded_initial_state",
            "label": "政府采购公告 / 采购意向公开",
        }
    ]


def test_site_search_config_is_discovered_from_bootstrap_state_and_kept_same_origin() -> None:
    state = {
        "preview": [
            {
                "models": {
                    "isShowGlobalSearch": True,
                    "searchUrl": "/site/search",
                }
            },
            {
                "models": {
                    "postSearchUrl": "https://example.gov.cn:8443/api/search",
                }
            },
            {
                "models": {
                    "postSearchUrl": "/portal/all",
                    "noticeArticleUrl": "/site/detail",
                }
            },
            {
                "models": {
                    "postSearchUrl": "https://untrusted.example/api/search",
                }
            },
        ]
    }
    markup = f"<script>window.__INITIAL_STATE__={json.dumps(state)};</script>"

    assert _extract_site_search_config(markup, "https://example.gov.cn/") == {
        "searchPageUrl": "https://example.gov.cn/site/search",
        "searchEndpoint": "https://example.gov.cn/portal/all",
        "detailBaseUrl": "https://example.gov.cn/site/detail",
    }


def _site_search_api_result() -> AgentToolExecutionResult:
    return AgentToolExecutionResult(
        ok=True,
        summary="ok",
        data={
            "json": {
                "success": True,
                "result": {
                    "data": {
                        "total": 1,
                        "data": [
                            {
                                "firstCode": "ZcyAnnouncement",
                                "parentId": 600007,
                                "articleId": "abc+/==",
                                "title": "医院<em>采购</em>公告",
                                "content": "<p>公开招标采购内容</p>",
                                "publishDate": 1785254400000,
                                "districtName": "杭州市本级",
                                "pathName": "采购公告 | 招标公告",
                                "projectCode": "ZJ-001",
                                "projectName": "医疗设备采购",
                            }
                        ],
                    }
                },
            }
        },
    )


@pytest.mark.asyncio
async def test_site_search_uses_bootstrap_api_without_browser(monkeypatch) -> None:
    home_state = {
        "preview": [
            {
                "models": {
                    "isShowGlobalSearch": True,
                    "searchUrl": "/site/search",
                }
            }
        ]
    }
    search_state = {
        "preview": [
            {
                "models": {
                    "postSearchUrl": "/portal/all",
                    "noticeArticleUrl": "/site/detail",
                }
            }
        ]
    }
    fetched_urls: list[str] = []
    api_payloads: list[dict] = []

    async def fake_fetch_public_html(url: str, timeout_seconds: int):
        fetched_urls.append(url)
        if "/site/search" in url:
            return (
                f"<script>window.__INITIAL_STATE__={json.dumps(search_state)};</script>",
                url,
            )
        return (
            f"<script>window.__INITIAL_STATE__={json.dumps(home_state)};</script>",
            "https://example.gov.cn/",
        )

    async def fake_web_api_fetch(payload, session):
        api_payloads.append(payload)
        return _site_search_api_result()

    monkeypatch.setattr(dynamic_web, "_fetch_public_html", fake_fetch_public_html)
    monkeypatch.setattr(dynamic_web, "_web_api_fetch", fake_web_api_fetch)

    result = await _web_site_search(
        {
            "site_url": "https://example.gov.cn/",
            "query": "医疗设备",
            "search_mode": "title",
            "page_no": 2,
            "page_size": 5,
            "category_code": "ZcyAnnouncement",
            "subcategory_code": "",
            "district_codes": ["330100"],
            "published_after": None,
            "published_before": None,
            "order": "latest",
            "timeout_seconds": 20,
        },
        None,
    )

    assert result.ok is True
    assert len(fetched_urls) == 2
    assert urlparse(fetched_urls[1]).path == "/site/search"
    assert parse_qs(urlparse(fetched_urls[1]).query) == {"k": ["医疗设备"], "type": ["1"]}
    assert api_payloads[0]["url"] == "https://example.gov.cn/portal/all"
    assert api_payloads[0]["json_body"] == {
        "keyword": "医疗设备",
        "firstCode": "ZcyAnnouncement",
        "secondCode": "",
        "districtCode": ["330100"],
        "publishDateBegin": None,
        "publishDateEnd": None,
        "pageNo": 2,
        "pageSize": 5,
        "isTitleSearch": 1,
        "order": "desc",
    }
    assert result.data["quality"]["browserRequired"] is False
    assert result.data["results"][0]["title"] == "医院采购公告"
    detail_url = urlparse(result.data["results"][0]["url"])
    assert detail_url.path == "/site/detail"
    assert parse_qs(detail_url.query) == {
        "categoryCode": ["ZcyAnnouncement"],
        "parentId": ["600007"],
        "articleId": ["abc+/=="],
    }


@pytest.mark.asyncio
async def test_site_search_adapter_cache_hit_and_ttl_expiry(monkeypatch) -> None:
    home_state = {"preview": [{"models": {"isShowGlobalSearch": True, "searchUrl": "/site/search"}}]}
    search_state = {
        "preview": [{"models": {"postSearchUrl": "/portal/all", "noticeArticleUrl": "/site/detail"}}]
    }
    fetched_urls: list[str] = []
    api_payloads: list[dict] = []
    clock = [1000.0]

    async def fake_fetch_public_html(url: str, timeout_seconds: int):
        fetched_urls.append(url)
        state = search_state if "/site/search" in url else home_state
        return f"<script>window.__INITIAL_STATE__={json.dumps(state)};</script>", url

    async def fake_web_api_fetch(payload, session):
        api_payloads.append(payload)
        return _site_search_api_result()

    monkeypatch.setenv("SITE_SEARCH_ADAPTER_TTL_SECONDS", "60")
    monkeypatch.setattr(dynamic_web, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dynamic_web, "_fetch_public_html", fake_fetch_public_html)
    monkeypatch.setattr(dynamic_web, "_web_api_fetch", fake_web_api_fetch)

    base_payload = {
        "site_url": "https://example.gov.cn/",
        "search_mode": "title",
        "page_no": 1,
        "page_size": 5,
        "timeout_seconds": 20,
    }
    first = await _web_site_search({**base_payload, "query": "医疗设备"}, None)
    second = await _web_site_search({**base_payload, "query": "办公设备"}, None)

    assert first.ok is True
    assert first.data["adapterCache"] == {
        "hit": False,
        "refreshed": False,
        "stored": True,
        "ttlSeconds": 60,
    }
    assert second.ok is True
    assert second.data["adapterCache"]["hit"] is True
    assert second.data["quality"]["adapterSource"] == "memory_cache"
    assert len(fetched_urls) == 2
    assert parse_qs(urlparse(api_payloads[1]["headers"]["Referer"]).query)["k"] == ["办公设备"]

    clock[0] += 61
    expired = await _web_site_search({**base_payload, "query": "消防设备"}, None)

    assert expired.ok is True
    assert expired.data["adapterCache"]["hit"] is False
    assert len(fetched_urls) == 4


@pytest.mark.asyncio
async def test_site_search_refreshes_stale_cached_adapter_once(monkeypatch) -> None:
    home_state = {"preview": [{"models": {"isShowGlobalSearch": True, "searchUrl": "/site/search"}}]}
    search_state = {
        "preview": [{"models": {"postSearchUrl": "/portal/all", "noticeArticleUrl": "/site/detail"}}]
    }
    fetched_urls: list[str] = []
    api_calls = 0

    async def fake_fetch_public_html(url: str, timeout_seconds: int):
        fetched_urls.append(url)
        state = search_state if "/site/search" in url else home_state
        return f"<script>window.__INITIAL_STATE__={json.dumps(state)};</script>", url

    async def fake_web_api_fetch(payload, session):
        nonlocal api_calls
        api_calls += 1
        if api_calls == 2:
            return AgentToolExecutionResult(ok=False, summary="HTTP 404", errors=["stale endpoint"])
        return _site_search_api_result()

    monkeypatch.setattr(dynamic_web, "_fetch_public_html", fake_fetch_public_html)
    monkeypatch.setattr(dynamic_web, "_web_api_fetch", fake_web_api_fetch)
    payload = {
        "site_url": "https://example.gov.cn/",
        "query": "医疗设备",
        "search_mode": "title",
        "page_no": 1,
        "page_size": 5,
        "timeout_seconds": 20,
    }

    warmup = await _web_site_search(payload, None)
    refreshed = await _web_site_search({**payload, "query": "办公设备"}, None)

    assert warmup.ok is True
    assert refreshed.ok is True
    assert refreshed.data["adapterCache"]["hit"] is True
    assert refreshed.data["adapterCache"]["refreshed"] is True
    assert refreshed.data["quality"]["adapterSource"] == "embedded_initial_state"
    assert len(fetched_urls) == 4
    assert api_calls == 3


@pytest.mark.asyncio
async def test_web_api_fetch_rejects_private_urls_and_credentials() -> None:
    private_result = await _web_api_fetch({"url": "http://127.0.0.1/data", "method": "GET"}, None)
    credential_result = await _web_api_fetch(
        {
            "url": "https://example.gov.cn/data",
            "method": "POST",
            "headers": {"Authorization": "Bearer secret"},
            "json_body": {"page": 1},
        },
        None,
    )
    sensitive_body_result = await _web_api_fetch(
        {
            "url": "https://example.gov.cn/data",
            "method": "POST",
            "json_body": {"page": 1, "access_token": "secret"},
        },
        None,
    )

    assert private_result.ok is False
    assert "内网" in private_result.summary or "本地" in private_result.summary
    assert credential_result.ok is False
    assert "请求头" in credential_result.summary
    assert sensitive_body_result.ok is False
    assert "敏感参数" in sensitive_body_result.summary


@pytest.mark.asyncio
async def test_web_api_fetch_replays_public_json_request(monkeypatch) -> None:
    captured_requests = []

    async def handler(request):
        captured_requests.append(request)
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={"items": [{"title": "公告一"}], "total": 1},
        )

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(dynamic_web.httpx, "AsyncHTTPTransport", lambda proxy=None: transport)
    monkeypatch.setattr(dynamic_web, "_is_private_host", lambda hostname: False)

    result = await _web_api_fetch(
        {
            "url": "https://example.gov.cn/api/notices",
            "method": "POST",
            "query": {"page": 1},
            "headers": {"Content-Type": "application/json"},
            "json_body": {"pageSize": 20},
            "max_chars": 5000,
        },
        None,
    )

    assert result.ok is True
    assert result.data["json"]["items"][0]["title"] == "公告一"
    assert captured_requests[0].url.query == b"page=1"
    assert json.loads(captured_requests[0].content) == {"pageSize": 20}


class _FakePlaywrightRequest:
    url = "https://example.gov.cn/api/notices?page=1&access_token=secret"
    method = "POST"
    resource_type = "xhr"
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        "cookie": "session=secret",
    }
    post_data = '{"page":1,"password":"secret"}'
    failure = None


class _FakePlaywrightResponse:
    def __init__(self, request):
        self.request = request
        self.status = 200
        self.headers = {"content-type": "application/json"}


class _FakeLocator:
    async def inner_text(self, *, timeout):
        return "公告一\n公告二"


class _FakePage:
    def __init__(self, goto_error=None):
        self.url = "https://example.gov.cn/list"
        self.handlers = {}
        self.closed = False
        self.goto_error = goto_error

    async def route(self, pattern, handler):
        self.route_pattern = pattern
        self.route_handler = handler

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    async def goto(self, url, *, wait_until, timeout):
        if self.goto_error:
            raise self.goto_error
        self.url = url
        request = _FakePlaywrightRequest()
        for handler in self.handlers.get("request", []):
            handler(request)
        response = _FakePlaywrightResponse(request)
        for handler in self.handlers.get("response", []):
            handler(response)

    async def wait_for_selector(self, selector, *, state, timeout):
        self.waited_selector = selector

    async def wait_for_timeout(self, wait_ms):
        self.waited_ms = wait_ms

    async def wait_for_load_state(self, state, *, timeout):
        self.waited_load_state = state

    async def title(self):
        return "公开公告"

    def locator(self, selector):
        return _FakeLocator()

    async def close(self):
        self.closed = True


class _FakeContext:
    def __init__(self, page):
        self.page = page
        self.closed = False

    async def new_page(self):
        return self.page

    async def close(self):
        self.closed = True


class _FakeChromium:
    def __init__(self, browser):
        self.browser = browser

    async def launch(self, **kwargs):
        self.launch_kwargs = kwargs
        return self.browser


class _FakeDirectBrowser:
    def __init__(self, context):
        self.context = context
        self.closed = False
        self.version = "Fake Chrome 1.0"

    async def new_context(self, **kwargs):
        self.context_kwargs = kwargs
        return self.context

    async def close(self):
        self.closed = True


class _FakePlaywright:
    def __init__(self, goto_error=None):
        self.page = _FakePage(goto_error=goto_error)
        self.context = _FakeContext(self.page)
        self.browser = _FakeDirectBrowser(self.context)
        self.chromium = _FakeChromium(self.browser)
        self.stopped = False

    async def stop(self):
        self.stopped = True


class _FakePlaywrightManager:
    def __init__(self, playwright):
        self.playwright = playwright

    async def start(self):
        return self.playwright


@pytest.mark.asyncio
async def test_browser_network_discovery_returns_candidates_and_closes_resources(monkeypatch) -> None:
    import playwright.async_api

    fake_playwright = _FakePlaywright()
    monkeypatch.setattr(
        playwright.async_api,
        "async_playwright",
        lambda: _FakePlaywrightManager(fake_playwright),
    )
    monkeypatch.setattr(dynamic_web, "_resolve_browser_executable", lambda: None)
    monkeypatch.setattr(dynamic_web, "_is_private_host", lambda hostname: False)
    monkeypatch.delenv("BROWSER_PROXY_SERVER", raising=False)
    monkeypatch.delenv("BROWSER_USE_PROXY_SERVER", raising=False)

    result = await _browser_network_discover(
        {
            "url": "https://example.gov.cn/list",
            "wait_ms": 0,
            "timeout_seconds": 5,
            "max_events": 20,
            "max_chars": 1000,
        },
        None,
    )

    assert result.ok is True
    assert result.data["text"] == "公告一\n公告二"
    candidate = result.data["candidateApis"][0]
    assert candidate["url"].endswith("access_token=%5BREDACTED%5D")
    assert candidate["postData"]["password"] == "[REDACTED]"
    assert "cookie" not in candidate["headers"]
    assert result.data["browserDiagnostics"]["proxyMode"] == "direct"
    assert result.data["browserDiagnostics"]["networkIdleReached"] is True
    assert "--no-proxy-server" in fake_playwright.chromium.launch_kwargs["args"]
    assert fake_playwright.page.closed is True
    assert fake_playwright.context.closed is True
    assert fake_playwright.browser.closed is True
    assert fake_playwright.stopped is True


@pytest.mark.asyncio
async def test_browser_network_discovery_retries_connection_errors_in_compatibility_mode(monkeypatch) -> None:
    import playwright.async_api

    attempts = [
        _FakePlaywright(goto_error=RuntimeError("Page.goto: net::ERR_CONNECTION_CLOSED")),
        _FakePlaywright(),
    ]

    def fake_async_playwright():
        return _FakePlaywrightManager(attempts.pop(0))

    monkeypatch.setattr(playwright.async_api, "async_playwright", fake_async_playwright)
    monkeypatch.setattr(dynamic_web, "_resolve_browser_executable", lambda: None)
    monkeypatch.setattr(dynamic_web, "_is_private_host", lambda hostname: False)
    monkeypatch.delenv("BROWSER_PROXY_SERVER", raising=False)
    monkeypatch.delenv("BROWSER_USE_PROXY_SERVER", raising=False)

    result = await _browser_network_discover(
        {
            "url": "https://example.gov.cn/list",
            "wait_ms": 0,
            "timeout_seconds": 5,
            "max_events": 20,
            "max_chars": 1000,
        },
        None,
    )

    assert result.ok is True
    assert result.data["browserDiagnostics"]["attemptCount"] == 2
    assert result.data["browserDiagnostics"]["compatibilityMode"] is True
    assert result.data["browserDiagnostics"]["previousErrorCategory"] == "connection_closed"
