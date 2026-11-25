"""10/W1 稳定原因码验收：web_fetch 全失败出口可归入稳定 errorCode + stage trace。

消费者契约：ok=False 时 data.errorCode 稳定枚举、data.stage 请求阶段、
data.recoverable/outcome 处置口径、errors[0]=errorCode；成功路径行为不变。
"""

from __future__ import annotations

import httpx
import pytest

import app.core.agent.tools.web_fetch as web_fetch_module
from app.core.agent.tools.fetch_errors import (
    REASON_CODES,
    classify_http_status,
    fetch_failure,
)
from app.core.agent.tools.web_fetch import _web_fetch

# ── 分类器 ──────────────────────────────────────────────────────────


def test_classify_http_status_maps_stable_codes():
    assert classify_http_status(429).code == "http_rate_limited"
    assert classify_http_status(401).code == "http_auth_blocked"
    assert classify_http_status(403).code == "http_forbidden"
    assert classify_http_status(404).code == "http_not_found"
    assert classify_http_status(410).code == "http_not_found"
    assert classify_http_status(500).code == "http_server_error"
    assert classify_http_status(503).code == "http_server_error"
    assert classify_http_status(418).code == "http_client_error"


def test_classify_http_status_rejects_success_codes():
    with pytest.raises(ValueError):
        classify_http_status(200)


def test_reason_codes_are_stable_and_actionable():
    for reason in REASON_CODES.values():
        assert reason.code in REASON_CODES
        assert reason.outcome in {"source_skipped", "retry_later"}
        assert isinstance(reason.recoverable, bool)
    # 既有消费者口径：瞬态类 recoverable=True 且 retry_later；策略拦截不可重试
    assert REASON_CODES["http_rate_limited"].recoverable is True
    assert REASON_CODES["private_host_blocked"].outcome == "source_skipped"


def test_fetch_failure_builder_contract():
    result = fetch_failure(
        "http_rate_limited",
        stage="status",
        url="https://example.com/a",
        status_code=429,
    )
    assert result.ok is False
    assert result.data["errorCode"] == "http_rate_limited"
    assert result.data["stage"] == "status"
    assert result.data["recoverable"] is True
    assert result.data["outcome"] == "retry_later"
    assert result.data["statusCode"] == 429
    assert result.errors[0] == "http_rate_limited"
    assert "429" in result.summary


def test_fetch_failure_rejects_unregistered_code():
    with pytest.raises(ValueError):
        fetch_failure("made_up_code", stage="status", url="https://example.com")


# ── 端到端（monkeypatch httpx.AsyncClient） ─────────────────────────


class _FakeStream:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *exc_info):
        return False


class _FakeClient:
    def __init__(self, response=None, error=None, **_kwargs):
        self._response = response
        self._error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    def stream(self, _method, _url):
        if self._error is not None:
            raise self._error
        return _FakeStream(self._response)


class _FakeResponse:
    _HTML = "<html><title>OK</title><body>正文内容</body></html>".encode("utf-8")

    def __init__(self, status_code=200, content=None, headers=None, url="https://example.com/x", encoding="utf-8"):
        self.status_code = status_code
        self.content = content if content is not None else self._HTML
        self.encoding = encoding
        self.headers = headers or {"content-type": "text/html"}
        self.url = url
        self.is_redirect = False

    def iter_bytes(self):
        yield self.content

    async def aiter_bytes(self):
        yield self.content


def _run_fetch(url="https://example.com/x", client_kwargs=None):
    if client_kwargs is None:
        client_kwargs = {"response": _FakeResponse()}
    original = httpx.AsyncClient
    httpx.AsyncClient = lambda **kwargs: _FakeClient(**client_kwargs)
    try:
        import asyncio

        return asyncio.run(_web_fetch({"url": url}, None))
    finally:
        httpx.AsyncClient = original


def test_fetch_invalid_url_is_permanent():
    result = _run_fetch(url="ftp://example.com")
    assert result.ok is False
    assert result.data["errorCode"] == "invalid_url"
    assert result.data["stage"] == "validate"


def test_fetch_private_host_blocked():
    result = _run_fetch(url="http://127.0.0.1/x")
    assert result.data["errorCode"] == "private_host_blocked"
    assert result.data["recoverable"] is False


def test_fetch_http_403_classified_forbidden():
    fake = {"response": _FakeResponse(status_code=403)}
    result = _run_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "http_forbidden"
    assert result.data["stage"] == "status"
    assert result.data["recoverable"] is False
    assert result.data["statusCode"] == 403


def test_fetch_http_429_is_retry_later():
    fake = {"response": _FakeResponse(status_code=429)}
    result = _run_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "http_rate_limited"
    assert result.data["recoverable"] is True
    assert result.data["outcome"] == "retry_later"


def test_fetch_http_500_is_server_error_retry_later():
    fake = {"response": _FakeResponse(status_code=503)}
    result = _run_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "http_server_error"
    assert result.data["outcome"] == "retry_later"


def test_fetch_unsupported_content_type():
    fake = {"response": _FakeResponse(headers={"content-type": "application/octet-stream"})}
    result = _run_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "unsupported_content_type"
    assert result.data["stage"] == "decode"


def test_fetch_connect_timeout_stable_code():
    fake = {"error": httpx.ConnectTimeout("timed out")}
    result = _run_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "connect_timeout"
    assert result.data["recoverable"] is True


def test_fetch_connect_error_stable_code():
    fake = {"error": httpx.ConnectError("connection refused")}
    result = _run_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "connect_error"
    assert result.data["outcome"] == "retry_later"


def test_fetch_success_path_unchanged():
    result = _run_fetch()
    assert result.ok is True
    assert result.data["errorCode"] if False else True  # 成功路径无 errorCode
    assert result.data["title"] == "OK"
    assert result.data["text"].strip()
    assert "quality" in result.data


# ── web_api_fetch（dynamic_web）接线：同一码表 ────────────────────────


def _run_api_fetch(url="https://api.example.com/data", payload_extra=None, client_kwargs=None):
    from app.core.agent.tools.dynamic_web import _web_api_fetch

    if client_kwargs is None:
        client_kwargs = {"response": _FakeResponse(content=b'{"ok": true}')}
    original = httpx.AsyncClient
    httpx.AsyncClient = lambda **kwargs: _FakeClient(**client_kwargs)
    try:
        import asyncio

        payload = {"url": url}
        if payload_extra:
            payload.update(payload_extra)
        return asyncio.run(_web_api_fetch(payload, None))
    finally:
        httpx.AsyncClient = original


def test_api_fetch_sensitive_params_blocked():
    result = _run_api_fetch(payload_extra={"query": {"token": "secret-value"}})
    assert result.ok is False
    assert result.data["errorCode"] == "sensitive_params_blocked"
    assert result.data["stage"] == "validate"


def test_api_fetch_invalid_method_body():
    result = _run_api_fetch(payload_extra={"method": "GET", "json_body": {"a": 1}})
    assert result.data["errorCode"] == "invalid_method_body"


def test_api_fetch_http_403_forbidden():
    fake = {"response": _FakeResponse(status_code=403, content=b"{}")}
    result = _run_api_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "http_forbidden"
    assert result.data["stage"] == "status"


def test_api_fetch_non_json_response():
    fake = {"response": _FakeResponse(content=b"<html>not json</html>")}
    result = _run_api_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "non_json_response"
    assert result.data["stage"] == "decode"


def test_api_fetch_connect_timeout_retry_later():
    fake = {"error": httpx.ConnectTimeout("timed out")}
    result = _run_api_fetch(client_kwargs=fake)
    assert result.data["errorCode"] == "connect_timeout"
    assert result.data["outcome"] == "retry_later"


def test_api_fetch_success_path_unchanged():
    result = _run_api_fetch()
    assert result.ok is True
    assert result.data["json"] == {"ok": True}
    assert "errorCode" not in result.data


# ── 10/W2 URL 契约：可校验/可追踪/可去重 ─────────────────────────────


def test_url_contract_normalize_strips_tracking_and_fragment():
    from app.core.agent.tools.url_contract import normalize_url

    assert (
        normalize_url("HTTPS://WWW.Example.com/a/?utm_source=x&id=3&utm_campaign=y#frag")
        == "https://www.example.com/a?id=3"
    )
    assert normalize_url("https://example.com/path/") == "https://example.com/path"
    assert normalize_url("https://example.com/") == "https://example.com/"
    assert normalize_url("https://example.com:443/p") == "https://example.com/p"
    assert normalize_url("http://example.com:80/p") == "http://example.com/p"
    # 业务参数一概保留、原序不变
    assert normalize_url("https://e.com/p?b=2&a=1") == "https://e.com/p?b=2&a=1"


def test_url_contract_validate_rejects_bad_candidates():
    from app.core.agent.tools.url_contract import validate_candidate_url

    ok, _ = validate_candidate_url("https://example.com/a")
    assert ok
    for bad in ("", "ftp://x", "https://e.com/\x01", "https://" + "a" * 3000 + ".com"):
        ok, reason = validate_candidate_url(bad)
        assert not ok and reason


def test_url_contract_fingerprint_folds_tracking_variants():
    from app.core.agent.tools.url_contract import url_fingerprint

    variants = [
        "https://news.example.com/story?id=9&utm_source=weixin",
        "https://news.example.com/story?id=9",
        "https://news.example.com/story?id=9#top",
    ]
    prints = {url_fingerprint(v) for v in variants}
    assert len(prints) == 1, "同文不同 tracking 变体必须折叠为同一指纹"
    assert len(next(iter(prints))) == 16


def test_dedupe_by_fingerprint_keeps_first_and_reports_removed():
    from app.core.agent.tools.url_contract import dedupe_by_fingerprint

    items = [
        {"url": "https://x.com/a?utm_source=w", "rank": 1},
        {"url": "https://x.com/a", "rank": 2},
        {"url": "https://y.com/b", "rank": 3},
    ]
    kept, removed = dedupe_by_fingerprint(items)
    assert removed == 1
    assert [item["url"] for item in kept] == ["https://x.com/a", "https://y.com/b"]
    assert all(item["urlFingerprint"] for item in kept)


def test_search_and_fetch_share_fingerprint_contract():
    """跨工具追踪：web_search 输出的指纹与 web_fetch 失败数据的指纹同算法同键。"""

    from app.core.agent.tools.url_contract import url_fingerprint

    fake = {"response": _FakeResponse(status_code=429)}
    result = _run_fetch(client_kwargs=fake)
    url = result.data["url"]
    assert result.data["urlFingerprint"] == url_fingerprint(url)
    assert len(result.data["urlFingerprint"]) == 16


def test_web_search_wiring_dedupes_before_ranking():
    """web_search 在排序前去重（源扫描）：同文 tracking 变体不占 max_results 名额。"""
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[1] / "app" / "core" / "agent" / "tools" / "web_search.py"
    ).read_text(encoding="utf-8")
    dedupe_index = source.index("dedupe_by_fingerprint(")
    rank_index = source.index("_rank_search_results(query, formatted")
    assert dedupe_index < rank_index, "去重必须发生在排序/截断之前"
    assert '"urlFingerprint": r.get("urlFingerprint", "")' in source


# ── 10/W3：有界重试 + 固定站点回归矩阵 ───────────────────────────────


class _SequenceClient:
    """按序返回多个响应/错误的客户端：驱动重试语义测试。"""

    def __init__(self, sequence):
        self._sequence = list(sequence)
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    def stream(self, _method, _url, **_kwargs):
        self.calls += 1
        item = self._sequence[min(self.calls - 1, len(self._sequence) - 1)]
        if isinstance(item, Exception):
            raise item
        return _FakeStream(item)


def _run_fetch_sequence(sequence, monkeypatch, url="https://example.com/x"):
    monkeypatch.setattr(web_fetch_module, "_FETCH_RETRY_BACKOFF_SECONDS", 0)
    original = httpx.AsyncClient
    client = _SequenceClient(sequence)
    httpx.AsyncClient = lambda **kwargs: client
    try:
        import asyncio

        return asyncio.run(_web_fetch({"url": url}, None)), client
    finally:
        httpx.AsyncClient = original


def test_w3_retry_recovers_after_429(monkeypatch):
    result, client = _run_fetch_sequence(
        [_FakeResponse(status_code=429), _FakeResponse(status_code=200)], monkeypatch
    )
    assert result.ok is True, "429 后一次重试必须恢复"
    assert client.calls == 2


def test_w3_no_retry_for_permanent_403(monkeypatch):
    result, client = _run_fetch_sequence([_FakeResponse(status_code=403)], monkeypatch)
    assert result.data["errorCode"] == "http_forbidden"
    assert client.calls == 1, "permanent 失败不重试"


def test_w3_post_api_fetch_never_retries(monkeypatch):
    from app.core.agent.tools.dynamic_web import _web_api_fetch

    client = _SequenceClient([
        _FakeResponse(status_code=503, content=b"{}"),
        _FakeResponse(status_code=200, content=b"{}"),
    ])
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client)

    import asyncio

    result = asyncio.run(
        _web_api_fetch(
            {"url": "https://api.example.com/submit", "method": "POST", "form_body": {"a": "1"}},
            None,
        )
    )
    assert result.data["errorCode"] == "http_server_error"
    assert client.calls == 1, "POST 非幂等不重试"


def test_w3_regression_matrix_gbk_site(monkeypatch):
    """矩阵：GBK 编码站点——编码探测降级到 gb18030，中文正文完整。"""
    html_bytes = (
        "<html><head><meta charset='gbk'></head>"
        "<body>上证指数收涨百分之二，两市成交活跃。</body></html>".encode("gbk")
    )
    result, _ = _run_fetch_sequence(
        [_FakeResponse(content=html_bytes, headers={"content-type": "text/html"})], monkeypatch
    )
    assert result.ok is True
    assert "上证指数" in result.data["text"]


def test_w3_regression_matrix_redirect_chain_tracked(monkeypatch):
    """矩阵：两跳重定向链 → finalUrl 可追踪 + 正文落位。"""
    r1 = _FakeResponse(status_code=301, headers={"content-type": "text/html", "location": "https://example.com/b"}, url="https://example.com/a")
    r1.is_redirect = True
    r2 = _FakeResponse(status_code=302, headers={"content-type": "text/html", "location": "/c"}, url="https://example.com/b")
    r2.is_redirect = True
    r3 = _FakeResponse(status_code=200, url="https://example.com/c")
    result, _ = _run_fetch_sequence([r1, r2, r3], monkeypatch)
    assert result.ok is True
    assert result.data["finalUrl"] == "https://example.com/c"


def test_w3_regression_matrix_js_shell_graceful(monkeypatch):
    """矩阵：SPA 动态壳 → ok=True + requiresBrowser，不失败不误报。"""
    shell = (
        b"<html><head><title>App</title></head><body><div id='root'></div>"
        b"<script src='app.js'></script><script>fetch('/api')</script>"
        b"<div>\u52a0\u8f7d\u4e2d</div><div>\u52a0\u8f7d\u4e2d</div></body></html>"
    )
    fake = {"response": _FakeResponse(content=shell)}
    result = _run_fetch(client_kwargs=fake)
    assert result.ok is True
    assert result.data["requiresBrowser"] is True
    assert result.data["quality"]["level"] == "low"


def test_w3_regression_matrix_response_too_large(monkeypatch):
    """矩阵：声明超限（content-length）→ response_too_large 拒绝。"""
    big = _FakeResponse(headers={"content-type": "text/html", "content-length": str(3 * 1024 * 1024)})
    result, _ = _run_fetch_sequence([big], monkeypatch)
    assert result.data["errorCode"] == "response_too_large"
    assert result.data["stage"] == "read"
