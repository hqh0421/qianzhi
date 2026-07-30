from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import browser_use
import browser_use.browser
import httpx
import pytest

from app.core.agent.tools import browser as browser_tools
from app.core.agent.tools import dynamic_web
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
    _looks_like_javascript_shell,
    _score_fetch_quality,
)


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


def test_javascript_shell_exposes_browser_diagnostics_for_agent_decision() -> None:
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
