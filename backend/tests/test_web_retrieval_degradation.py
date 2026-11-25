"""10/W4 详情提取与降级链回归矩阵。

覆盖统一质量评分（content_quality）、确定性升级门、web_retrieve 确定性降级链
（站内 API → 浏览器网络发现 → 只读 RPA）、升级留痕（route.escalations）与
全败稳定失败码（content_extraction_failed，空壳页面不再标成成功）。
"""

from __future__ import annotations

import httpx
import pytest

from app.core.agent.tools import dynamic_web, web_retrieval
from app.core.agent.tools.content_quality import (
    escalation_gate,
    score_json_content,
    score_text_content,
)
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.core.agent.tools.web_fetch import _bootstrap_candidate_apis, _web_fetch
from app.core.agent.tools.web_retrieval import _web_retrieve

_BOOTSTRAP_MARKUP = """<html><head><title>测试门户</title></head><body>
<div id="app">首页</div>
<script>window.__INITIAL_STATE__ = {"comp": {"articleListInterface": "/api/portal/notices",
"noticeTabList": [{"tabCategoryCode": "ZHB", "tabName": "通知公告"}], "showPageSize": 10}};</script>
</body></html>"""

_PLAIN_MARKUP = "<html><head><title>静态页</title></head><body><p>" + "正文内容。" * 200 + "</p></body></html>"


def _fake_fetch_response(url: str, markup: str) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"content-type": "text/html; charset=utf-8"},
        content=markup.encode("utf-8"),
        request=httpx.Request("GET", url),
    )


# ---------------- 统一质量评分 ----------------


def test_score_text_content_levels_and_score() -> None:
    high = score_text_content("正文内容。\n" * 200, "标题", source="static_html")
    assert high["level"] == "high"
    assert high["score"] >= 85
    assert high["source"] == "static_html"

    medium = score_text_content("正文内容。\n" * 60, "标题")
    assert medium["level"] == "medium"

    short = score_text_content("加载中", "")
    assert short["level"] == "low"
    assert "too_short" in short["reasons"]

    shell = score_text_content("正文" * 400, "标题", javascript_shell=True)
    assert shell["level"] == "low"
    assert shell["requiresBrowser"] is True
    assert shell["contentCompleteness"] == "low"


def test_score_json_content_levels() -> None:
    ok = score_json_content('{"items": [1, 2]}', truncated=False, content_type="application/json")
    assert ok["level"] == "high"
    assert ok["jsonChars"] == len('{"items": [1, 2]}')

    empty = score_json_content("")
    assert empty["level"] == "low"
    assert empty["reasons"] == ["empty_json_payload"]


# ---------------- 确定性升级门 ----------------


def test_escalation_gate_javascript_shell_with_evidence() -> None:
    reason, evidence = escalation_gate(
        {
            "url": "https://example.gov.cn/list",
            "requiresBrowser": True,
            "quality": {
                "level": "low",
                "requiresBrowser": True,
                "signals": {"dynamicDataShell": True, "loadingMarkerCount": 3, "requiresBrowser": True},
            },
        },
        ok=True,
    )
    assert reason == "javascript_render_required"
    assert evidence["signals"]["dynamicDataShell"] is True


def test_escalation_gate_low_quality_static_extraction() -> None:
    reason, evidence = escalation_gate(
        {
            "url": "https://example.gov.cn/page",
            "quality": {"level": "low", "reasons": ["too_short"], "textChars": 40},
        },
        ok=True,
    )
    assert reason == "low_quality_extraction"
    assert evidence["qualityReasons"] == ["too_short"]
    assert evidence["textChars"] == 40


def test_escalation_gate_never_escalates_network_failures() -> None:
    reason, _ = escalation_gate({"statusCode": 429, "quality": {"level": "low"}}, ok=False)
    assert reason is None

    reason, _ = escalation_gate({"url": "https://example.gov.cn/x", "errorCode": "connect_error"}, ok=False)
    assert reason is None


def test_escalation_gate_passthrough_site_search_reasons() -> None:
    reason, evidence = escalation_gate({"quality": {"level": "low", "reason": "search_adapter_not_found"}}, ok=False)
    assert reason == "search_adapter_not_found"
    assert evidence == {"reason": "search_adapter_not_found"}

    reason, _ = escalation_gate({"quality": {"level": "high"}}, ok=True)
    assert reason is None


# ---------------- web_fetch 站内 API 候选（bootstrap hints）----------------


@pytest.mark.asyncio
async def test_web_fetch_emits_bootstrap_candidate_apis(monkeypatch) -> None:
    monkeypatch.setattr(dynamic_web, "_is_private_host", lambda host: False)

    async def fake_download(url: str, timeout_seconds: int):
        return markup.encode("utf-8"), _fake_fetch_response(url, markup)

    markup = _BOOTSTRAP_MARKUP
    monkeypatch.setattr(web_retrieval, "_web_fetch", _web_fetch)
    from app.core.agent.tools import web_fetch as web_fetch_module

    monkeypatch.setattr(web_fetch_module, "_download_once", fake_download)

    result = await _web_fetch({"url": "https://example.gov.cn/list"}, None)

    assert result.ok is True
    candidates = result.data["candidateApis"]
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate["url"] == "https://example.gov.cn/api/portal/notices"
    assert candidate["method"] == "POST"
    assert candidate["sameOrigin"] is True
    assert candidate["source"] == "static_bootstrap_state"
    assert candidate["postData"] == {"code": "ZHB", "pageSize": 10}


@pytest.mark.asyncio
async def test_web_fetch_without_bootstrap_state_has_no_candidates(monkeypatch) -> None:
    monkeypatch.setattr(dynamic_web, "_is_private_host", lambda host: False)

    async def fake_download(url: str, timeout_seconds: int):
        return markup.encode("utf-8"), _fake_fetch_response(url, markup)

    markup = _PLAIN_MARKUP
    from app.core.agent.tools import web_fetch as web_fetch_module

    monkeypatch.setattr(web_fetch_module, "_download_once", fake_download)

    result = await _web_fetch({"url": "https://example.gov.cn/plain"}, None)

    assert result.ok is True
    assert result.data["candidateApis"] == []


def test_bootstrap_candidate_apis_rejects_cross_origin_hints() -> None:
    markup = _BOOTSTRAP_MARKUP.replace("/api/portal/notices", "https://other.example.com/api/notices")
    candidates = _bootstrap_candidate_apis(markup, "https://example.gov.cn/list")
    assert candidates == []


# ---------------- web_retrieve 确定性降级链 ----------------


@pytest.mark.asyncio
async def test_low_quality_static_extraction_escalates_to_browser_discovery(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="静态提取质量不足",
            data={
                "url": payload["url"],
                "quality": {"level": "low", "reasons": ["too_short"], "textChars": 40},
            },
        )

    async def fail_api_fetch(payload, session):
        raise AssertionError("no candidates -> must not attempt site API leg")

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="已渲染",
            data={"url": payload["url"], "text": "渲染后的公告正文内容" * 60, "quality": {"level": "medium"}},
        )

    async def fail_ai_fallback(payload, session):
        raise AssertionError("rendered medium text must not fall through to AI fallback")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fail_api_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fail_ai_fallback)

    result = await _web_retrieve(
        {"url": "https://example.gov.cn/page", "mode": "auto", "intent": "read", "timeout_seconds": 30},
        None,
    )

    assert result.ok is True
    route = result.data["route"]
    assert route["reasonCode"] == "low_quality_extraction"
    assert route["escalated"] is True
    assert route["outcomeCode"] == "dynamic_render_sufficient"
    assert route["escalations"][0]["from"] == "simple_fetch"
    assert route["escalations"][0]["reasonCode"] == "low_quality_extraction"
    assert route["escalations"][0]["evidence"]["qualityReasons"] == ["too_short"]
    assert route["escalations"][1] == {
        "from": "site_api",
        "to": "browser_discovery",
        "reasonCode": "no_site_api_candidates",
        "evidence": {"candidateCount": 0},
    }
    assert [call["name"] for call in result.data["toolCalls"]] == ["web_fetch", "browser_network_discover"]


@pytest.mark.asyncio
async def test_site_api_replayed_without_browser_from_static_hints(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="JavaScript shell",
            data={
                "url": payload["url"],
                "requiresBrowser": True,
                "quality": {"level": "low", "requiresBrowser": True},
                "candidateApis": [
                    {
                        "url": "https://example.gov.cn/api/portal/notices",
                        "method": "POST",
                        "headers": {"content-type": "application/json"},
                        "postData": {"code": "ZHB", "pageSize": 10},
                        "sameOrigin": True,
                    }
                ],
            },
        )

    async def fail_discover(payload, session):
        raise AssertionError("site API success must not start the browser")

    async def fake_api_fetch(payload, session):
        assert payload["url"] == "https://example.gov.cn/api/portal/notices"
        assert payload["method"] == "POST"
        assert payload["json_body"] == {"code": "ZHB", "pageSize": 10}
        return AgentToolExecutionResult(
            ok=True,
            summary="api ok",
            data={"url": payload["url"], "json": {"result": {"data": []}}, "quality": {"level": "high"}},
        )

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fail_discover)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fake_api_fetch)

    result = await _web_retrieve(
        {"url": "https://example.gov.cn/list", "mode": "auto", "intent": "read", "timeout_seconds": 30},
        None,
    )

    assert result.ok is True
    route = result.data["route"]
    assert route["reasonCode"] == "javascript_render_required"
    assert route["outcomeCode"] == "site_api_replayed"
    assert route["escalated"] is True
    assert [call["name"] for call in result.data["toolCalls"]] == ["web_fetch", "web_api_fetch"]


@pytest.mark.asyncio
async def test_all_legs_exhausted_returns_stable_failure_not_shell_success(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="JavaScript shell",
            data={"url": payload["url"], "requiresBrowser": True, "quality": {"level": "low", "requiresBrowser": True}},
        )

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="渲染出空壳",
            data={"url": payload["url"], "finalUrl": payload["url"], "text": "", "quality": {"level": "low"}},
        )

    async def fail_api_fetch(payload, session):
        raise AssertionError("no candidates anywhere -> no API attempt")

    async def fake_ai_fallback(payload, session):
        return AgentToolExecutionResult(ok=False, summary="AI 浏览器提取失败", errors=["browser_use_failed"])

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fail_api_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fake_ai_fallback)

    result = await _web_retrieve(
        {"url": "https://example.gov.cn/list", "mode": "auto", "intent": "read", "timeout_seconds": 30},
        None,
    )

    # 10/W4 验收核心：空壳页面不得标成成功
    assert result.ok is False
    assert result.data["errorCode"] == "content_extraction_failed"
    assert result.data["stage"] == "extract"
    assert result.data["outcome"] == "source_skipped"
    assert result.data["recoverable"] is False
    route = result.data["route"]
    assert route["reasonCode"] == "complex_path_exhausted"
    assert route["escalated"] is True
    chain = [(item["from"], item["to"]) for item in route["escalations"]]
    assert chain == [
        ("simple_fetch", "complex_path"),
        ("site_api", "browser_discovery"),
        ("browser_discovery", "read_only_rpa"),
        ("read_only_rpa", "stop"),
    ]
    assert route["escalations"][2]["evidence"]["renderedLevel"] == "low"
    assert [call["name"] for call in result.data["toolCalls"]] == [
        "web_fetch",
        "browser_network_discover",
        "browser_use_extract",
    ]


@pytest.mark.asyncio
async def test_direct_rpa_mode_accepts_sufficient_rendered_text(monkeypatch) -> None:
    async def fail_web_fetch(payload, session):
        raise AssertionError("rpa mode must not run the simple fetch leg")

    async def fail_api_fetch(payload, session):
        raise AssertionError("sufficient rendered text must not trigger API replay")

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="已渲染完整正文",
            data={"url": payload["url"], "text": "完整的公告正文" * 300, "quality": {"level": "high"}},
        )

    async def fail_ai_fallback(payload, session):
        raise AssertionError("sufficient rendered text must not call AI fallback")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fail_web_fetch)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fail_api_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fail_ai_fallback)

    result = await _web_retrieve(
        {"url": "https://example.gov.cn/list", "mode": "rpa", "intent": "read", "timeout_seconds": 30},
        None,
    )

    assert result.ok is True
    route = result.data["route"]
    assert route["reasonCode"] == "explicit_rpa_mode"
    assert route["outcomeCode"] == "dynamic_render_sufficient"
    assert route["escalated"] is False


@pytest.mark.asyncio
async def test_low_quality_render_tries_discovered_apis_before_ai_fallback(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="JavaScript shell",
            data={"url": payload["url"], "requiresBrowser": True, "quality": {"level": "low", "requiresBrowser": True}},
        )

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="渲染不足",
            data={
                "url": payload["url"],
                "text": "加载中",
                "quality": {"level": "low"},
                "candidateApis": [
                    {
                        "url": "https://example.gov.cn/api/list",
                        "method": "GET",
                        "headers": {},
                        "sameOrigin": True,
                    }
                ],
            },
        )

    async def fail_api_fetch(payload, session):
        from app.core.agent.tools.fetch_errors import STAGE_STATUS, fetch_failure

        return fetch_failure("http_server_error", stage=STAGE_STATUS, url=payload["url"], status_code=500)

    async def fail_ai_fallback(payload, session):
        raise AssertionError("AI fallback must be skipped when allowAiFallback is false")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fail_api_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fail_ai_fallback)

    result = await _web_retrieve(
        {
            "url": "https://example.gov.cn/list",
            "mode": "auto",
            "intent": "read",
            "timeout_seconds": 30,
            "allow_ai_fallback": False,
        },
        None,
    )

    assert result.ok is False
    assert result.data["errorCode"] == "content_extraction_failed"
    route = result.data["route"]
    assert route["escalations"][2]["evidence"]["apiErrorCodes"] == ["http_server_error"]
    assert route["escalations"][-1]["reasonCode"] == "dynamic_leg_exhausted"


@pytest.mark.asyncio
async def test_ai_fallback_success_uses_read_only_rpa_outcome(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="JavaScript shell",
            data={"url": payload["url"], "requiresBrowser": True, "quality": {"level": "low", "requiresBrowser": True}},
        )

    async def fake_browser_discover(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="渲染不足",
            data={"url": payload["url"], "text": "", "quality": {"level": "low"}},
        )

    async def fail_api_fetch(payload, session):
        raise AssertionError("no candidates -> no API attempt")

    async def fake_ai_fallback(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="AI 浏览器已提取正文",
            data={"url": payload["url"], "text": "AI 提取的正文", "quality": {"level": "medium"}},
        )

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_network_discover", fake_browser_discover)
    monkeypatch.setattr(web_retrieval, "_web_api_fetch", fail_api_fetch)
    monkeypatch.setattr(web_retrieval, "_browser_use_extract", fake_ai_fallback)

    result = await _web_retrieve(
        {"url": "https://example.gov.cn/list", "mode": "auto", "intent": "read", "timeout_seconds": 30},
        None,
    )

    assert result.ok is True
    route = result.data["route"]
    assert route["outcomeCode"] == "ai_browser_fallback"
    assert route["escalations"][-1]["from"] == "browser_discovery"
    assert route["escalations"][-1]["to"] == "read_only_rpa"


@pytest.mark.asyncio
async def test_simple_mode_low_quality_never_escalates(monkeypatch) -> None:
    async def fake_web_fetch(payload, session):
        return AgentToolExecutionResult(
            ok=True,
            summary="低质量静态提取",
            data={"url": payload["url"], "quality": {"level": "low", "reasons": ["too_short"], "textChars": 40}},
        )

    async def fail_complex(*args, **kwargs):
        raise AssertionError("simple mode must never escalate")

    monkeypatch.setattr(web_retrieval, "_web_fetch", fake_web_fetch)
    monkeypatch.setattr(web_retrieval, "_run_complex_path", fail_complex)

    result = await _web_retrieve(
        {"url": "https://example.gov.cn/page", "mode": "simple", "intent": "read", "timeout_seconds": 30},
        None,
    )

    assert result.ok is True
    assert result.data["route"]["selectedRoute"] == "simple"
    assert result.data["route"]["reasonCode"] == "simple_quality_sufficient"
    assert result.data["route"]["escalated"] is False
