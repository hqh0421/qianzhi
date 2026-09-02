"""Tests for regex + vision login detection in the RPA browser tool."""

from __future__ import annotations

import pytest

from app.core.agent import rpa_login_detection
from app.core.agent.rpa_login_detection import (
    _parse_requires_login,
    extract_screenshot_base64,
    strip_screenshot_payloads,
    vision_login_required,
)
from app.core.agent.tools import web_retrieval
from app.core.agent.tools.web_retrieval import _ACCESS_CONTROL_PATTERN, _run_browser_task


def test_access_control_pattern_covers_common_chinese_login_phrases() -> None:
    for phrase in ("扫码登录", "登录超时，请重新登录", "会话已过期", "请使用账号登录"):
        assert _ACCESS_CONTROL_PATTERN.search(phrase), phrase


def test_parse_requires_login_accepts_json_and_variants() -> None:
    assert _parse_requires_login('{"requiresLogin": true, "reason": "扫码登录页"}') is True
    assert _parse_requires_login('结论：{"requiresLogin": false} 完毕') is False
    assert _parse_requires_login("requires_login: TRUE") is True
    assert _parse_requires_login("无法判断页面状态") is None


def test_extract_and_strip_screenshot_payloads() -> None:
    steps = [
        {"action": "snapshot", "stdout": "page"},
        {"action": "screenshot", "screenshotBase64": "QUJD"},
    ]
    assert extract_screenshot_base64(steps) == "QUJD"
    strip_screenshot_payloads(steps)
    assert extract_screenshot_base64(steps) == ""
    assert all("screenshotBase64" not in step for step in steps)


@pytest.mark.asyncio
async def test_vision_check_skips_without_multimodal_model(monkeypatch) -> None:
    async def fake_resolve(_session, _workspace_id):
        return None

    monkeypatch.setattr(rpa_login_detection, "resolve_vision_model_config", fake_resolve)
    verdict = await vision_login_required(
        object(), workspace_id="ws", screenshot_base64="QUJD", url="https://example.com"
    )
    assert verdict is None


@pytest.mark.asyncio
async def test_vision_check_returns_model_verdict(monkeypatch) -> None:
    class FakeConfig:
        provider_id = "openai-compatible"
        base_url = "http://llm.local/v1"
        api_key = "sk-test"
        is_full_url = False
        model = "vision-model"

    class FakeResponse:
        text = '{"requiresLogin": true, "reason": "扫码登录页"}'

    class FakeProvider:
        http_client = None

        def __init__(self) -> None:
            self.calls = []

        async def chat_completion(self, *, model, messages, temperature, max_tokens):
            self.calls.append(messages)
            return FakeResponse()

    async def fake_resolve(_session, _workspace_id):
        return FakeConfig()

    provider = FakeProvider()
    monkeypatch.setattr(rpa_login_detection, "resolve_vision_model_config", fake_resolve)
    monkeypatch.setattr(rpa_login_detection, "create_provider", lambda *args, **kwargs: provider)
    verdict = await vision_login_required(
        object(), workspace_id="ws", screenshot_base64="QUJD", url="https://mp.weixin.qq.com"
    )
    assert verdict is True
    content = provider.calls[0][0]["content"]
    assert any(part.get("type") == "text" for part in content)
    image_part = next(part for part in content if part.get("type") == "image_url")
    assert image_part["image_url"]["url"] == "data:image/png;base64,QUJD"


def _prepare_worker_env(monkeypatch, session_id: str) -> None:
    monkeypatch.setenv("STEEL_BROWSER_URL", "http://127.0.0.1:18300")
    monkeypatch.setattr(web_retrieval.settings, "rpa_worker_enabled", True)
    web_retrieval._HOSTED_RPA_SESSIONS.clear()

    async def fake_create(url, *, actor_user_id, workspace_id, **_kwargs):
        web_retrieval._HOSTED_RPA_SESSIONS[session_id] = {
            "cdpUrl": "ws://steel-browser:9223/devtools/browser/secret",
            "liveViewUrl": f"http://127.0.0.1:18300/v1/sessions/{session_id}/player",
            "actorUserId": actor_user_id,
            "workspaceId": workspace_id,
            "targetUrl": url,
            "expiresAt": float("inf"),
        }
        return {"provider": "steel", "sessionId": session_id, "liveViewUrl": "http://viewer"}

    monkeypatch.setattr(web_retrieval, "_create_hosted_login_session", fake_create)


@pytest.mark.asyncio
async def test_browser_task_returns_waiting_login_when_vision_flags_login_page(monkeypatch) -> None:
    _prepare_worker_env(monkeypatch, "steel-vision")
    seen: dict = {}

    class FakeWorker:
        async def run(self, **kwargs):
            seen["commands"] = kwargs["commands"]
            return {
                "runId": kwargs["run_id"],
                "status": "succeeded",
                "steps": [
                    {"action": "open", "ok": True, "stdout": '{"url":"https://mp.weixin.qq.com"}'},
                    {"action": "snapshot", "ok": True, "snapshotId": "snap-1", "stdout": "Example heading"},
                    {"action": "screenshot", "ok": True, "screenshotBase64": "SU1H"},
                ],
            }

    async def fake_vision(_session, *, workspace_id, screenshot_base64, url):
        seen["vision"] = (workspace_id, screenshot_base64, url)
        return True

    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    monkeypatch.setattr(web_retrieval, "vision_login_required", fake_vision)
    result = await _run_browser_task(
        {
            "url": "https://mp.weixin.qq.com",
            "objective": "检查登录状态",
            "actor_user_id": "vision-user",
            "workspace_id": "vision-workspace",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "waiting_login"
    assert result.data["reasonCode"] == "user_login_required"
    assert result.data["loginDetection"] == "vision"
    assert seen["vision"] == ("vision-workspace", "SU1H", "https://mp.weixin.qq.com")
    assert seen["commands"][-1] == {"action": "screenshot"}
    assert all("screenshotBase64" not in step for step in result.data["steps"])


@pytest.mark.asyncio
async def test_regex_detection_takes_priority_over_vision(monkeypatch) -> None:
    _prepare_worker_env(monkeypatch, "steel-regex")
    vision_calls = []

    class FakeWorker:
        async def run(self, **kwargs):
            return {
                "runId": kwargs["run_id"],
                "status": "succeeded",
                "steps": [
                    {"action": "open", "ok": True, "stdout": '{"url":"https://mp.weixin.qq.com"}'},
                    {"action": "snapshot", "ok": True, "snapshotId": "snap-1", "stdout": "登录超时，请重新登录"},
                    {"action": "screenshot", "ok": True, "screenshotBase64": "SU1H"},
                ],
            }

    async def fake_vision(*_args, **_kwargs):
        vision_calls.append(1)
        return True

    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    monkeypatch.setattr(web_retrieval, "vision_login_required", fake_vision)
    result = await _run_browser_task(
        {
            "url": "https://mp.weixin.qq.com",
            "objective": "检查登录状态",
            "actor_user_id": "regex-user",
            "workspace_id": "regex-workspace",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "waiting_login"
    assert result.data["loginDetection"] == "regex"
    assert vision_calls == []
    assert all("screenshotBase64" not in step for step in result.data["steps"])


@pytest.mark.asyncio
async def test_vision_uncertainty_keeps_success_path(monkeypatch) -> None:
    _prepare_worker_env(monkeypatch, "steel-open")

    class FakeWorker:
        async def run(self, **kwargs):
            return {
                "runId": kwargs["run_id"],
                "status": "succeeded",
                "steps": [
                    {"action": "open", "ok": True, "stdout": '{"url":"https://example.com"}'},
                    {"action": "snapshot", "ok": True, "snapshotId": "snap-1", "stdout": "Example heading"},
                    {"action": "screenshot", "ok": True, "screenshotBase64": "SU1H"},
                ],
            }

    async def fake_vision(*_args, **_kwargs):
        return None

    monkeypatch.setattr(web_retrieval, "RpaWorkerService", FakeWorker)
    monkeypatch.setattr(web_retrieval, "vision_login_required", fake_vision)
    result = await _run_browser_task(
        {
            "url": "https://example.com",
            "objective": "读取页面",
            "actor_user_id": "open-user",
            "workspace_id": "open-workspace",
        },
        None,
    )
    assert result.ok is True
    assert result.data["status"] == "partial"
    assert result.data.get("loginDetection") is None
