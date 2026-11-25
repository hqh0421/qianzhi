"""Deterministic tools for JavaScript pages and their public JSON APIs."""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections import OrderedDict
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from threading import Lock
from time import monotonic
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from pydantic import Field

from app.core.agent.tools.browser import (
    _browser_launch_args,
    _resolve_browser_executable,
    _resolve_browser_proxy,
)
from app.core.agent.tools.content_quality import score_json_content, score_text_content
from app.core.agent.tools.fetch_errors import (
    STAGE_DECODE,
    STAGE_DNS_CONNECT,
    STAGE_READ,
    STAGE_REDIRECT,
    STAGE_STATUS,
    STAGE_TLS,
    STAGE_VALIDATE,
    classify_http_status,
    fetch_failure,
)
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.agent.tools.url_contract import url_fingerprint
from app.core.agent.tools.web_fetch import _clean_html_text, _is_private_host
from app.schemas.model import BaseSchema

_MAX_API_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_CAPTURED_BODY_CHARS = 4096
_MAX_CONSOLE_ERRORS = 20
_ALLOWED_REQUEST_HEADERS = {
    "accept",
    "content-type",
    "origin",
    "referer",
    "x-requested-with",
}
_SENSITIVE_NAME_PATTERN = re.compile(
    r"(?:^|[-_])(authorization|cookie|credential|password|passwd|secret|session|signature|token|api[-_]?key)(?:$|[-_])",
    re.IGNORECASE,
)


def _browser_concurrency() -> int:
    raw = os.environ.get("BROWSER_DISCOVERY_MAX_CONCURRENCY", "2")
    try:
        return max(1, min(8, int(raw)))
    except ValueError:
        return 2


_BROWSER_SEMAPHORE = asyncio.Semaphore(_browser_concurrency())


@dataclass(frozen=True)
class _SiteSearchAdapterCacheEntry:
    config: dict[str, str]
    expires_at: float


_SITE_SEARCH_ADAPTER_CACHE: OrderedDict[str, _SiteSearchAdapterCacheEntry] = OrderedDict()
_SITE_SEARCH_ADAPTER_CACHE_LOCK = Lock()


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(maximum, int(os.environ.get(name, str(default)))))
    except ValueError:
        return default


def _site_search_adapter_ttl_seconds() -> int:
    return _bounded_env_int("SITE_SEARCH_ADAPTER_TTL_SECONDS", 3600, 60, 86400)


def _site_search_adapter_max_entries() -> int:
    return _bounded_env_int("SITE_SEARCH_ADAPTER_MAX_ENTRIES", 128, 1, 512)


def _normalized_origin(url: str) -> str:
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    port = parsed.port
    default_port = 443 if parsed.scheme.lower() == "https" else 80 if parsed.scheme.lower() == "http" else None
    port_suffix = f":{port}" if port is not None and port != default_port else ""
    return f"{parsed.scheme.lower()}://{hostname}{port_suffix}"


def _site_search_adapter_cache_key(url: str) -> str:
    return _normalized_origin(url)


def _get_site_search_adapter(cache_key: str) -> dict[str, str] | None:
    now = monotonic()
    with _SITE_SEARCH_ADAPTER_CACHE_LOCK:
        entry = _SITE_SEARCH_ADAPTER_CACHE.get(cache_key)
        if entry is None:
            return None
        if entry.expires_at <= now:
            _SITE_SEARCH_ADAPTER_CACHE.pop(cache_key, None)
            return None
        _SITE_SEARCH_ADAPTER_CACHE.move_to_end(cache_key)
        return dict(entry.config)


def _cache_site_search_adapter(cache_key: str, config: dict[str, str]) -> bool:
    safe_config: dict[str, str] = {}
    for name in ("searchPageUrl", "searchEndpoint", "detailBaseUrl"):
        value = str(config.get(name) or "").strip()
        if not value:
            continue
        valid, _ = _validate_public_http_url(value)
        if not valid or _normalized_origin(value) != cache_key:
            return False
        safe_config[name] = value
    if not safe_config.get("searchPageUrl") or not safe_config.get("searchEndpoint"):
        return False

    with _SITE_SEARCH_ADAPTER_CACHE_LOCK:
        _SITE_SEARCH_ADAPTER_CACHE[cache_key] = _SiteSearchAdapterCacheEntry(
            config=safe_config,
            expires_at=monotonic() + _site_search_adapter_ttl_seconds(),
        )
        _SITE_SEARCH_ADAPTER_CACHE.move_to_end(cache_key)
        while len(_SITE_SEARCH_ADAPTER_CACHE) > _site_search_adapter_max_entries():
            _SITE_SEARCH_ADAPTER_CACHE.popitem(last=False)
    return True


def _evict_site_search_adapter(cache_key: str) -> None:
    with _SITE_SEARCH_ADAPTER_CACHE_LOCK:
        _SITE_SEARCH_ADAPTER_CACHE.pop(cache_key, None)


def _clear_site_search_adapter_cache() -> None:
    with _SITE_SEARCH_ADAPTER_CACHE_LOCK:
        _SITE_SEARCH_ADAPTER_CACHE.clear()


class BrowserNetworkDiscoverInput(BaseSchema):
    url: str = Field(description="需要渲染并发现公开数据接口的完整 http/https URL")
    wait_selector: str | None = Field(
        default=None,
        alias="waitSelector",
        description="可选的页面稳定选择器；仅等待元素出现，不执行点击或提交",
    )
    wait_ms: int = Field(default=2500, alias="waitMs", ge=0, le=10000, description="DOMContentLoaded 后额外等待毫秒数")
    timeout_seconds: int = Field(default=20, alias="timeoutSeconds", ge=5, le=45, description="导航超时秒数")
    max_events: int = Field(default=120, alias="maxEvents", ge=20, le=300, description="最多保留的网络请求数")
    max_chars: int = Field(default=12000, alias="maxChars", ge=1000, le=30000, description="渲染正文最大字符数")


class WebApiFetchInput(BaseSchema):
    url: str = Field(description="已发现的公开 JSON 接口 URL")
    method: Literal["GET", "POST"] = Field(default="GET", description="公开接口请求方法")
    query: dict[str, Any] = Field(default_factory=dict, description="查询参数")
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="有限公开请求头；仅接受 Accept、Content-Type、Origin、Referer、X-Requested-With",
    )
    json_body: Any | None = Field(default=None, alias="jsonBody", description="POST JSON 请求体")
    form_body: dict[str, Any] | None = Field(default=None, alias="formBody", description="POST 表单请求体")
    timeout_seconds: int = Field(default=15, alias="timeoutSeconds", ge=3, le=30, description="请求超时秒数")
    max_chars: int = Field(default=20000, alias="maxChars", ge=1000, le=50000, description="返回 JSON 文本最大字符数")


class WebSiteSearchInput(BaseSchema):
    site_url: str = Field(alias="siteUrl", description="站点首页或站内搜索页的完整 http/https URL")
    query: str = Field(min_length=1, max_length=200, description="站内搜索关键词")
    search_mode: Literal["title", "full_text"] = Field(
        default="title",
        alias="searchMode",
        description="搜索标题或全文",
    )
    page_no: int = Field(default=1, alias="pageNo", ge=1, le=200, description="结果页码")
    page_size: int = Field(default=10, alias="pageSize", ge=1, le=20, description="每页结果数")
    category_code: str = Field(default="", alias="categoryCode", max_length=100, description="可选一级栏目代码")
    subcategory_code: str = Field(
        default="",
        alias="subcategoryCode",
        max_length=100,
        description="可选二级栏目代码",
    )
    district_codes: list[str] = Field(
        default_factory=list,
        alias="districtCodes",
        max_length=20,
        description="可选区划代码列表",
    )
    published_after: date | None = Field(
        default=None,
        alias="publishedAfter",
        description="可选发布日期起点 YYYY-MM-DD",
    )
    published_before: date | None = Field(
        default=None,
        alias="publishedBefore",
        description="可选发布日期终点 YYYY-MM-DD",
    )
    order: Literal["latest", "oldest"] = Field(default="latest", description="按发布日期从新到旧或从旧到新")
    timeout_seconds: int = Field(default=20, alias="timeoutSeconds", ge=5, le=30, description="单次 HTTP 请求超时秒数")


def _validate_public_http_url(url: str) -> tuple[bool, str]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False, "仅支持完整的 http/https URL"
    try:
        parsed.port
    except ValueError:
        return False, "URL 端口格式无效"
    if parsed.username or parsed.password:
        return False, "URL 不允许包含用户名或密码"
    if _is_private_host(parsed.hostname or ""):
        return False, "URL host 解析到本地、内网、组播或保留地址"
    return True, ""


def _is_sensitive_name(name: str) -> bool:
    normalized = re.sub(r"[^A-Za-z0-9_-]+", "-", str(name or ""))
    return bool(_SENSITIVE_NAME_PATTERN.search(normalized))


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if _is_sensitive_name(str(key)) else _redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value[:50]]
    return value


def _find_sensitive_keys(value: Any, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            key_text = str(key)
            path = f"{prefix}.{key_text}" if prefix else key_text
            if _is_sensitive_name(key_text):
                found.append(path)
            else:
                found.extend(_find_sensitive_keys(item, path))
    elif isinstance(value, list):
        for index, item in enumerate(value[:50]):
            found.extend(_find_sensitive_keys(item, f"{prefix}[{index}]"))
    return found


def _redact_url(url: str) -> str:
    parsed = urlparse(url)
    query = [
        (key, "[REDACTED]" if _is_sensitive_name(key) else value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
    ]
    return urlunparse(parsed._replace(query=urlencode(query), fragment=""))


def _safe_request_headers(headers: dict[str, str] | None) -> dict[str, str]:
    safe: dict[str, str] = {}
    for raw_name, raw_value in (headers or {}).items():
        name = str(raw_name).strip().lower()
        if name not in _ALLOWED_REQUEST_HEADERS:
            continue
        safe[name] = str(raw_value)[:1000]
    return safe


def _sanitize_post_data(post_data: str | None) -> Any:
    text = str(post_data or "")[:_MAX_CAPTURED_BODY_CHARS]
    if not text:
        return None
    try:
        return _redact_value(json.loads(text))
    except (TypeError, ValueError):
        pass
    if "=" in text:
        return {
            key: "[REDACTED]" if _is_sensitive_name(key) else value
            for key, value in parse_qsl(text, keep_blank_values=True)
        }
    return text


def _normalize_api_headers(headers: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    normalized: dict[str, str] = {}
    rejected: list[str] = []
    for raw_name, raw_value in headers.items():
        name = str(raw_name).strip().lower()
        if name not in _ALLOWED_REQUEST_HEADERS or _is_sensitive_name(name):
            rejected.append(str(raw_name))
            continue
        normalized[name] = str(raw_value)[:1000]
    return normalized, rejected


def _candidate_score(item: dict[str, Any], page_host: str) -> int:
    score = 0
    if item.get("resourceType") in {"fetch", "xhr"}:
        score += 5
    if "json" in str(item.get("contentType") or "").lower():
        score += 5
    if 200 <= int(item.get("status") or 0) < 300:
        score += 2
    if urlparse(str(item.get("url") or "")).hostname == page_host:
        score += 2
    return score


def _classify_browser_error(error: str) -> str:
    upper = str(error or "").upper()
    categories = (
        ("ERR_PROXY_CONNECTION_FAILED", "proxy_connection"),
        ("ERR_TUNNEL_CONNECTION_FAILED", "proxy_tunnel"),
        ("ERR_NAME_NOT_RESOLVED", "dns"),
        ("ERR_CERT_", "tls_certificate"),
        ("ERR_SSL_", "tls"),
        ("ERR_HTTP2_", "http2"),
        ("ERR_QUIC_", "quic"),
        ("ERR_CONNECTION_CLOSED", "connection_closed"),
        ("ERR_CONNECTION_RESET", "connection_reset"),
        ("TIMEOUT", "timeout"),
    )
    for marker, category in categories:
        if marker in upper:
            return category
    return "navigation"


def _should_retry_compatibility(error: str) -> bool:
    return _classify_browser_error(error) in {
        "proxy_connection",
        "proxy_tunnel",
        "http2",
        "quic",
        "connection_closed",
        "connection_reset",
    }


def _extract_initial_state(markup: str) -> Any | None:
    marker = re.search(r"window\.__INITIAL_STATE__\s*=\s*", markup)
    if marker is None:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(markup[marker.end() :])
        return value
    except ValueError:
        return None


def _build_component_request_body(models: dict[str, Any], tab: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": tab.get("tabCategoryCode"),
        "pageSize": int(models.get("showPageSize") or 10),
    }
    subset_codes = str(tab.get("tabSubsetCodes") or "").strip()
    if subset_codes:
        body["subCodes"] = [item.strip() for item in subset_codes.split(",") if item.strip()]
    if models.get("isStick") is not None:
        body["isStick"] = bool(models["isStick"])
    if models.get("isShowGrow"):
        body["needNewCnt"] = True
    if models.get("isShowValid"):
        body["needValidCount"] = True
    if models.get("isShowCount"):
        body["needTotal"] = True
    district_code = str(models.get("paramsDistrictCode") or "").strip()
    if district_code:
        body["districtCode"] = district_code
    for item in models.get("statusParamsList") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("paramName") or "").strip()
        if not name or _is_sensitive_name(name):
            continue
        array_value = str(item.get("paramArray") or "").strip()
        string_value = item.get("paramString")
        if array_value:
            body[name] = [value.strip() for value in array_value.split(",") if value.strip()]
        elif string_value is not None and string_value != "":
            body[name] = string_value
        elif item.get("isTrueOrFalse") is not None:
            body[name] = bool(item["isTrueOrFalse"])
    return {key: value for key, value in body.items() if value is not None}


def _extract_bootstrap_api_hints(markup: str, base_url: str) -> list[dict[str, Any]]:
    initial_state = _extract_initial_state(markup)
    if initial_state is None:
        return []
    hints: list[dict[str, Any]] = []
    seen: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            interface = str(value.get("articleListInterface") or "").strip()
            tabs = value.get("noticeTabList")
            if interface and isinstance(tabs, list):
                endpoint = urljoin(base_url, interface)
                valid, _ = _validate_public_http_url(endpoint)
                if valid:
                    for tab in tabs[:20]:
                        if not isinstance(tab, dict) or not tab.get("tabCategoryCode"):
                            continue
                        post_data = _build_component_request_body(value, tab)
                        dedupe_key = endpoint + json.dumps(post_data, ensure_ascii=False, sort_keys=True)
                        if dedupe_key in seen:
                            continue
                        seen.add(dedupe_key)
                        label_parts = [
                            str(value.get("componentTitle") or "").strip(),
                            str(tab.get("tabName") or "").strip(),
                        ]
                        hints.append(
                            {
                                "url": endpoint,
                                "method": "POST",
                                "resourceType": "bootstrap",
                                "headers": {
                                    "content-type": "application/json",
                                    "referer": base_url,
                                },
                                "postData": post_data,
                                "status": None,
                                "contentType": "application/json",
                                "score": 10,
                                "sameOrigin": True,
                                "source": "embedded_initial_state",
                                "label": " / ".join(part for part in label_parts if part),
                            }
                        )
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(initial_state)
    return hints[:40]


def _extract_site_search_config(markup: str, base_url: str) -> dict[str, str]:
    initial_state = _extract_initial_state(markup)
    if initial_state is None:
        return {}

    base_origin = _normalized_origin(base_url)
    config: dict[str, str] = {}

    def accept_same_origin(raw_url: Any) -> str:
        raw_value = str(raw_url or "").strip()
        if not raw_value:
            return ""
        candidate = urljoin(base_url, raw_value)
        valid, _ = _validate_public_http_url(candidate)
        if not valid or _normalized_origin(candidate) != base_origin:
            return ""
        return candidate

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            if "searchPageUrl" not in config:
                search_page_url = accept_same_origin(value.get("searchUrl"))
                if search_page_url and value.get("isShowGlobalSearch") is not False:
                    config["searchPageUrl"] = search_page_url
            if "searchEndpoint" not in config:
                search_endpoint = accept_same_origin(value.get("postSearchUrl"))
                if search_endpoint:
                    config["searchEndpoint"] = search_endpoint
                    detail_url = accept_same_origin(value.get("noticeArticleUrl"))
                    if detail_url:
                        config["detailBaseUrl"] = detail_url
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(initial_state)
    return config


async def _discover_site_search_adapter(
    site_url: str,
    *,
    query: str,
    search_mode: str,
    timeout_seconds: int,
) -> tuple[dict[str, str], str]:
    markup, final_url = await _fetch_public_html(site_url, timeout_seconds)
    config = _extract_site_search_config(markup, final_url)
    base_search_page_url = str(config.get("searchPageUrl") or final_url)
    search_page_url = _with_query_params(
        base_search_page_url,
        {
            "k": query,
            "type": "1" if search_mode == "title" else "0",
        },
    )

    if not config.get("searchEndpoint"):
        search_markup, search_page_url = await _fetch_public_html(search_page_url, timeout_seconds)
        page_config = _extract_site_search_config(search_markup, search_page_url)
        config.update({key: value for key, value in page_config.items() if value})

    config["searchPageUrl"] = base_search_page_url
    return config, search_page_url


def _with_query_params(url: str, params: dict[str, str]) -> str:
    parsed = urlparse(url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update(params)
    return urlunparse(parsed._replace(query=urlencode(query), fragment=""))


def _date_to_millis(value: date | None, *, end_of_day: bool) -> int | None:
    if value is None:
        return None
    china_timezone = timezone(timedelta(hours=8))
    boundary = time.max if end_of_day else time.min
    return int(datetime.combine(value, boundary, tzinfo=china_timezone).timestamp() * 1000)


def _clean_search_fragment(value: Any, *, max_chars: int) -> str:
    fragment = re.sub(r"(?is)</?(?:em|mark|strong)\b[^>]*>", "", str(value or ""))
    _, text = _clean_html_text(f"<div>{fragment}</div>")
    return text[:max_chars]


def _build_search_result_url(item: dict[str, Any], detail_base_url: str) -> str:
    if not detail_base_url:
        return ""
    params: dict[str, str] = {}
    for source_name, target_name in (
        ("firstCode", "categoryCode"),
        ("parentId", "parentId"),
        ("articleId", "articleId"),
    ):
        value = item.get(source_name)
        if value is not None and str(value):
            params[target_name] = str(value)
    return _with_query_params(detail_base_url, params) if params else detail_base_url


def _format_publish_date(value: Any) -> str | None:
    try:
        timestamp = float(value)
    except (TypeError, ValueError):
        return None
    china_timezone = timezone(timedelta(hours=8))
    return datetime.fromtimestamp(timestamp / 1000, tz=china_timezone).isoformat()


async def _fetch_public_html(url: str, timeout_seconds: int) -> tuple[str, str]:
    current_url = url
    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        follow_redirects=False,
        transport=httpx.AsyncHTTPTransport(proxy=None),
        trust_env=False,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
        },
    ) as client:
        for _ in range(6):
            valid, reason = _validate_public_http_url(current_url)
            if not valid:
                raise ValueError(reason)
            async with client.stream("GET", current_url) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("HTML 页面返回无 Location 的重定向")
                    current_url = urljoin(str(response.url), location)
                    continue
                if response.status_code >= 400:
                    raise ValueError(f"HTML 页面请求失败：HTTP {response.status_code}")
                body = await _read_limited_response(response)
                encoding = response.encoding or "utf-8"
                return body.decode(encoding, errors="replace"), str(response.url)
    raise ValueError("HTML 页面重定向次数超过 5 次")


async def _static_bootstrap_fallback(
    url: str,
    *,
    timeout_seconds: int,
    max_chars: int,
    browser_error: str,
) -> AgentToolExecutionResult | None:
    try:
        markup, final_url = await _fetch_public_html(url, timeout_seconds)
    except (httpx.HTTPError, ValueError):
        return None
    title, text = _clean_html_text(markup)
    hints = _extract_bootstrap_api_hints(markup, final_url)
    raw_text_chars = len(text)
    text = text[:max_chars]
    if not text and not hints:
        return None
    quality = {
        "level": "high" if hints else "medium" if raw_text_chars >= 300 else "low",
        "renderedTextChars": 0,
        "staticTextChars": raw_text_chars,
        "requestCount": 1,
        "candidateApiCount": len(hints),
        "browserError": browser_error[:500],
        "browserErrorCategory": _classify_browser_error(browser_error),
        "fallback": "embedded_initial_state",
    }
    return AgentToolExecutionResult(
        ok=True,
        summary=(
            f"浏览器连接失败后已读取页面启动数据《{title or final_url}》，"
            f"发现 {len(hints)} 个可复现的公开接口配置"
        ),
        data={
            "url": url,
            "finalUrl": final_url,
            "title": title,
            "text": text,
            "textChars": len(text),
            "rawTextChars": raw_text_chars,
            "truncated": raw_text_chars > max_chars,
            "candidateApis": hints[:20],
            "requestCount": 1,
            "consoleErrors": [],
            "blockedUrls": [],
            "browserError": browser_error[:1000],
            "browserDiagnostics": {
                "proxyMode": "explicit" if _resolve_browser_proxy() else "direct",
                "errorCategory": _classify_browser_error(browser_error),
                "fallback": "embedded_initial_state",
            },
            "quality": quality,
        },
    )


async def _close_browser_resources(page: Any, context: Any, browser: Any, playwright: Any) -> None:
    for resource in (page, context, browser):
        if resource is None:
            continue
        with suppress(BaseException):
            await asyncio.shield(resource.close())
    if playwright is not None:
        with suppress(BaseException):
            await asyncio.shield(playwright.stop())


async def _browser_network_discover(
    payload: dict[str, Any],
    session: Any | None,
) -> AgentToolExecutionResult:
    del session
    url = str(payload.get("url") or "").strip()
    valid, reason = _validate_public_http_url(url)
    if not valid:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"browser_network_discover 拒绝访问：{reason}",
            errors=[reason],
        )

    timeout_seconds = int(payload.get("timeout_seconds") or 20)
    wait_ms = int(payload.get("wait_ms") or 0)
    max_events = int(payload.get("max_events") or 120)
    max_chars = int(payload.get("max_chars") or 12000)
    wait_selector = str(payload.get("wait_selector") or "").strip()
    compatibility_mode = bool(payload.get("_compatibility_mode"))
    previous_browser_error = str(payload.get("_previous_browser_error") or "")

    page = context = browser = playwright = None
    requests: list[dict[str, Any]] = []
    requests_by_id: dict[int, dict[str, Any]] = {}
    response_tasks: set[asyncio.Task[Any]] = set()
    console_errors: list[dict[str, Any]] = []
    blocked_urls: list[str] = []
    host_safety: dict[str, bool] = {}
    navigation_error = ""
    navigation_status: int | None = None
    network_idle_reached = False
    intentionally_aborted_resources = 0
    suppressed_console_errors = 0

    def on_request(request: Any) -> None:
        if len(requests) >= max_events:
            return
        item = {
            "url": _redact_url(request.url),
            "method": request.method,
            "resourceType": request.resource_type,
            "headers": _safe_request_headers(request.headers),
            "postData": _sanitize_post_data(request.post_data),
            "status": None,
            "contentType": "",
        }
        requests.append(item)
        requests_by_id[id(request)] = item

    async def on_response(response: Any) -> None:
        item = requests_by_id.get(id(response.request))
        if item is None:
            return
        item["status"] = response.status
        headers = response.headers or {}
        item["contentType"] = str(headers.get("content-type") or "")[:200]

    def schedule_response(response: Any) -> None:
        task = asyncio.create_task(on_response(response))
        response_tasks.add(task)
        task.add_done_callback(response_tasks.discard)

    def on_request_failed(request: Any) -> None:
        item = requests_by_id.get(id(request))
        if item is not None:
            item["failure"] = str(request.failure or "")[:500]

    def on_page_error(error: Any) -> None:
        if len(console_errors) < _MAX_CONSOLE_ERRORS:
            console_errors.append({"type": "pageerror", "text": str(error)[:1000]})

    def on_console(message: Any) -> None:
        nonlocal suppressed_console_errors
        text = str(message.text)
        if intentionally_aborted_resources and text.startswith("Failed to load resource: net::ERR_FAILED"):
            suppressed_console_errors += 1
            return
        if message.type == "error" and len(console_errors) < _MAX_CONSOLE_ERRORS:
            console_errors.append({"type": "console", "text": text[:1000]})

    async def route_request(route: Any, request: Any) -> None:
        nonlocal intentionally_aborted_resources
        if request.resource_type in {"image", "media", "font"}:
            intentionally_aborted_resources += 1
            await route.abort()
            return
        parsed = urlparse(request.url)
        if parsed.scheme in {"data", "blob", "about"}:
            await route.continue_()
            return
        if parsed.scheme not in {"http", "https"}:
            blocked_urls.append(_redact_url(request.url))
            await route.abort()
            return
        hostname = parsed.hostname or ""
        is_safe = host_safety.get(hostname)
        if is_safe is None:
            is_safe = not _is_private_host(hostname)
            host_safety[hostname] = is_safe
        if not is_safe:
            if len(blocked_urls) < 20:
                blocked_urls.append(_redact_url(request.url))
            await route.abort()
            return
        await route.continue_()

    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
        from playwright.async_api import async_playwright

        async with _BROWSER_SEMAPHORE:
            playwright = await async_playwright().start()
            launch_kwargs: dict[str, Any] = {
                "headless": True,
                "args": _browser_launch_args(compatibility_mode=compatibility_mode),
            }
            executable = _resolve_browser_executable()
            if executable:
                launch_kwargs["executable_path"] = executable
            proxy = _resolve_browser_proxy()
            if proxy:
                launch_kwargs["proxy"] = proxy
            browser = await playwright.chromium.launch(**launch_kwargs)
            context = await browser.new_context(locale="zh-CN")
            page = await context.new_page()
            await page.route("**/*", route_request)
            page.on("request", on_request)
            page.on("response", schedule_response)
            page.on("requestfailed", on_request_failed)
            page.on("pageerror", on_page_error)
            page.on("console", on_console)
            try:
                navigation_response = await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=timeout_seconds * 1000,
                )
                navigation_status = navigation_response.status if navigation_response is not None else None
            except PlaywrightTimeoutError as exc:
                navigation_error = f"navigation_timeout: {str(exc)[:300]}"
            try:
                await page.wait_for_load_state(
                    "networkidle",
                    timeout=min(5000, timeout_seconds * 1000),
                )
                network_idle_reached = True
            except PlaywrightTimeoutError:
                network_idle_reached = False
            if wait_selector:
                try:
                    await page.wait_for_selector(
                        wait_selector,
                        state="attached",
                        timeout=min(timeout_seconds * 1000, 15000),
                    )
                except PlaywrightTimeoutError as exc:
                    navigation_error = f"selector_timeout: {str(exc)[:300]}"
            if wait_ms:
                await page.wait_for_timeout(wait_ms)
            if response_tasks:
                await asyncio.gather(*list(response_tasks), return_exceptions=True)

            final_url = str(page.url)
            final_valid, final_reason = _validate_public_http_url(final_url)
            if not final_valid:
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"动态页面重定向到不允许的地址：{final_reason}",
                    data={"url": url, "finalUrl": _redact_url(final_url), "blockedUrls": blocked_urls},
                    errors=[final_reason],
                )
            title = await page.title()
            with suppress(Exception):
                rendered_text = await page.locator("body").inner_text(timeout=3000)
            rendered_text = re.sub(r"\n\s*\n\s*\n+", "\n\n", locals().get("rendered_text", "")).strip()
            raw_text_chars = len(rendered_text)
            # 10/W4：渲染正文与静态抓取共用统一质量评分（截断前评分，避免 max_chars 影响分级）
            rendered_quality = score_text_content(rendered_text, title, source="rendered_html")
            rendered_text = rendered_text[:max_chars]

            page_host = urlparse(final_url).hostname or ""
            candidates = [
                dict(
                    item,
                    sameOrigin=urlparse(str(item.get("url") or "")).hostname == page_host,
                    score=_candidate_score(item, page_host),
                )
                for item in requests
                if (
                    item.get("resourceType") in {"fetch", "xhr"}
                    or "json" in str(item.get("contentType") or "").lower()
                )
                and int(item.get("status") or 0) < 400
            ]
            candidates.sort(key=lambda item: (-int(item["score"]), str(item["url"])))
            quality = {
                "level": rendered_quality["level"],
                "score": rendered_quality["score"],
                "reasons": rendered_quality["reasons"],
                "renderedTextChars": raw_text_chars,
                "requestCount": len(requests),
                "candidateApiCount": len(candidates),
                "navigationError": navigation_error or None,
                "navigationStatus": navigation_status,
                "networkIdleReached": network_idle_reached,
                "compatibilityMode": compatibility_mode,
            }
            ok = bool(rendered_text or candidates)
            return AgentToolExecutionResult(
                ok=ok,
                summary=(
                    f"已渲染动态页面《{title or final_url}》，得到 {raw_text_chars} 字符，"
                    f"发现 {len(candidates)} 个候选数据接口"
                ),
                data={
                    "url": url,
                    "finalUrl": final_url,
                    "title": title,
                    "text": rendered_text,
                    "textChars": len(rendered_text),
                    "rawTextChars": raw_text_chars,
                    "truncated": raw_text_chars > max_chars,
                    "candidateApis": candidates[:20],
                    "requestCount": len(requests),
                    "consoleErrors": console_errors,
                    "blockedUrls": blocked_urls,
                    "browserDiagnostics": {
                        "browserVersion": str(getattr(browser, "version", "") or ""),
                        "executable": os.path.basename(executable) if executable else "playwright-managed",
                        "proxyMode": "explicit" if proxy else "direct",
                        "compatibilityMode": compatibility_mode,
                        "attemptCount": 2 if previous_browser_error else 1,
                        "navigationStatus": navigation_status,
                        "networkIdleReached": network_idle_reached,
                        "intentionallyAbortedResourceCount": intentionally_aborted_resources,
                        "suppressedConsoleErrorCount": suppressed_console_errors,
                        "previousErrorCategory": (
                            _classify_browser_error(previous_browser_error) if previous_browser_error else None
                        ),
                    },
                    "quality": quality,
                },
                errors=[navigation_error] if navigation_error and not ok else None,
            )
    except ImportError as exc:
        fallback = await _static_bootstrap_fallback(
            url,
            timeout_seconds=timeout_seconds,
            max_chars=max_chars,
            browser_error=str(exc),
        )
        if fallback is not None:
            return fallback
        return AgentToolExecutionResult(
            ok=False,
            summary="Playwright 未安装，无法渲染动态页面",
            errors=[str(exc), "请安装 Python playwright 依赖，并确保 Chromium 可用。"],
        )
    except Exception as exc:
        error_text = str(exc)
        if not compatibility_mode and _should_retry_compatibility(error_text):
            await _close_browser_resources(page, context, browser, playwright)
            page = context = browser = playwright = None
            retry_payload = {
                **payload,
                "_compatibility_mode": True,
                "_previous_browser_error": error_text,
            }
            return await _browser_network_discover(retry_payload, None)
        combined_error = "\n".join(part for part in (previous_browser_error, error_text) if part)
        fallback = await _static_bootstrap_fallback(
            url,
            timeout_seconds=timeout_seconds,
            max_chars=max_chars,
            browser_error=combined_error,
        )
        if fallback is not None:
            return fallback
        return AgentToolExecutionResult(
            ok=False,
            summary=f"动态页面渲染失败：{error_text[:200]}",
            data={
                "url": url,
                "requestCount": len(requests),
                "consoleErrors": console_errors,
                "browserDiagnostics": {
                    "proxyMode": "explicit" if _resolve_browser_proxy() else "direct",
                    "compatibilityMode": compatibility_mode,
                    "attemptCount": 2 if previous_browser_error else 1,
                    "errorCategory": _classify_browser_error(error_text),
                    "previousErrorCategory": (
                        _classify_browser_error(previous_browser_error) if previous_browser_error else None
                    ),
                },
            },
            errors=[combined_error],
        )
    finally:
        await _close_browser_resources(page, context, browser, playwright)


async def _read_limited_response(response: httpx.Response) -> bytes:
    content_length = response.headers.get("content-length")
    if content_length:
        try:
            declared_size = int(content_length)
        except ValueError:
            declared_size = 0
        if declared_size > _MAX_API_RESPONSE_BYTES:
            raise ValueError(f"响应体超过 {_MAX_API_RESPONSE_BYTES} 字节限制")
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > _MAX_API_RESPONSE_BYTES:
            raise ValueError(f"响应体超过 {_MAX_API_RESPONSE_BYTES} 字节限制")
        chunks.append(chunk)
    return b"".join(chunks)


async def _web_api_fetch(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    del session
    original_url = str(payload.get("url") or "").strip()
    valid, reason = _validate_public_http_url(original_url)
    if not valid:
        code = "private_host_blocked" if "内网" in reason or "本地" in reason else "invalid_url"
        return fetch_failure(code, stage=STAGE_VALIDATE, url=original_url, summary_detail=reason)

    method = str(payload.get("method") or "GET").upper()
    query = dict(payload.get("query") or {})
    json_body = payload.get("json_body")
    form_body = payload.get("form_body")
    sensitive_fields = (
        _find_sensitive_keys(query, "query")
        + _find_sensitive_keys(json_body, "jsonBody")
        + _find_sensitive_keys(form_body, "formBody")
    )
    if sensitive_fields:
        return fetch_failure(
            "sensitive_params_blocked",
            stage=STAGE_VALIDATE,
            url=original_url,
            summary_detail=f"敏感字段：{', '.join(sensitive_fields[:20])}",
        )
    if method == "GET" and (json_body is not None or form_body):
        return fetch_failure(
            "invalid_method_body",
            stage=STAGE_VALIDATE,
            url=original_url,
            summary_detail="GET 不能携带 jsonBody/formBody",
        )
    if method == "POST" and json_body is not None and form_body:
        return fetch_failure(
            "invalid_method_body",
            stage=STAGE_VALIDATE,
            url=original_url,
            summary_detail="jsonBody 与 formBody 不能同时提供",
        )

    headers, rejected_headers = _normalize_api_headers(dict(payload.get("headers") or {}))
    if rejected_headers:
        return fetch_failure(
            "unsafe_request_header",
            stage=STAGE_VALIDATE,
            url=original_url,
            summary_detail=f"不允许的请求头：{', '.join(sorted(rejected_headers))}",
        )
    headers.setdefault("accept", "application/json, text/json;q=0.9")
    max_chars = int(payload.get("max_chars") or 20000)
    timeout_seconds = int(payload.get("timeout_seconds") or 15)
    current_url = original_url
    current_method = method

    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=False,
            transport=httpx.AsyncHTTPTransport(proxy=None),
            trust_env=False,
            headers={"User-Agent": "QianzhiAgent/1.0 (+web_api_fetch)", **headers},
        ) as client:
            for redirect_count in range(6):
                valid, reason = _validate_public_http_url(current_url)
                if not valid:
                    code = "private_host_blocked" if "内网" in reason or "本地" in reason else "redirect_insecure"
                    return fetch_failure(
                        code,
                        stage=STAGE_REDIRECT,
                        url=original_url,
                        final_url=current_url,
                        summary_detail=reason,
                    )
                request_kwargs: dict[str, Any] = {}
                if redirect_count == 0 and query:
                    request_kwargs["params"] = query
                if current_method == "POST":
                    if json_body is not None:
                        request_kwargs["json"] = json_body
                    elif form_body:
                        request_kwargs["data"] = form_body
                async with client.stream(current_method, current_url, **request_kwargs) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            return fetch_failure(
                                "redirect_missing_location",
                                stage=STAGE_REDIRECT,
                                url=original_url,
                                final_url=str(response.url),
                                status_code=response.status_code,
                            )
                        current_url = urljoin(str(response.url), location)
                        if response.status_code in {301, 302, 303}:
                            current_method = "GET"
                            json_body = None
                            form_body = None
                        continue

                    body = await _read_limited_response(response)
                    final_url = str(response.url)
                    content_type = response.headers.get("content-type", "")
                    if response.status_code >= 400:
                        reason = classify_http_status(response.status_code)
                        return fetch_failure(
                            reason.code,
                            stage=STAGE_STATUS,
                            url=original_url,
                            final_url=final_url,
                            status_code=response.status_code,
                            content_type=content_type,
                        )
                    encoding = response.encoding or "utf-8"
                    text = body.decode(encoding, errors="replace")
                    try:
                        parsed = json.loads(text)
                    except ValueError as exc:
                        return fetch_failure(
                            "non_json_response",
                            stage=STAGE_DECODE,
                            url=original_url,
                            final_url=final_url,
                            status_code=response.status_code,
                            content_type=content_type,
                            extra_data={"preview": text[:500]},
                            errors=[str(exc)],
                        )
                    serialized = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                    truncated = len(serialized) > max_chars
                    clipped = serialized[:max_chars]
                    quality = score_json_content(serialized, truncated=truncated, content_type=content_type)
                    return AgentToolExecutionResult(
                        ok=True,
                        summary=f"已读取公开 JSON 接口，返回 {len(clipped)} 字符" + ("（已截断）" if truncated else ""),
                        data={
                            "url": original_url,
                            "urlFingerprint": url_fingerprint(original_url),
                            "finalUrl": final_url,
                            "statusCode": response.status_code,
                            "contentType": content_type,
                            "text": clipped,
                            "json": parsed if not truncated else None,
                            "textChars": len(clipped),
                            "rawTextChars": len(serialized),
                            "truncated": truncated,
                            "quality": quality,
                        },
                    )
            return fetch_failure(
                "redirect_loop",
                stage=STAGE_REDIRECT,
                url=original_url,
                final_url=current_url,
            )
    except (httpx.HTTPError, ValueError) as exc:
        error_text = str(exc)
        if "字节限制" in error_text or "限制" in error_text and "响应体" in error_text:
            return fetch_failure(
                "response_too_large",
                stage=STAGE_READ,
                url=original_url,
                summary_detail=error_text[:160],
            )
        if isinstance(exc, httpx.ConnectTimeout):
            return fetch_failure("connect_timeout", stage=STAGE_DNS_CONNECT, url=original_url)
        if isinstance(exc, httpx.ReadTimeout):
            return fetch_failure("read_timeout", stage=STAGE_READ, url=original_url)
        if isinstance(exc, httpx.PoolTimeout):
            return fetch_failure("pool_timeout", stage=STAGE_DNS_CONNECT, url=original_url)
        if isinstance(exc, httpx.TimeoutException):
            return fetch_failure("request_timeout", stage=STAGE_READ, url=original_url)
        if isinstance(exc, httpx.ConnectError):
            cause_text = str(getattr(exc, "__cause__", None) or "").lower() + error_text.lower()
            stage = STAGE_TLS if ("ssl" in cause_text or "certificate" in cause_text) else STAGE_DNS_CONNECT
            code = "tls_error" if stage == STAGE_TLS else "connect_error"
            return fetch_failure(
                code,
                stage=stage,
                url=original_url,
                summary_detail=error_text[:160],
            )
        return fetch_failure(
            "request_error",
            stage=STAGE_DNS_CONNECT,
            url=original_url,
            summary_detail=error_text[:160],
        )


async def _web_site_search(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    del session
    site_url = str(payload.get("site_url") or "").strip()
    query = str(payload.get("query") or "").strip()
    valid, reason = _validate_public_http_url(site_url)
    if not valid:
        return AgentToolExecutionResult(ok=False, summary=f"web_site_search 拒绝访问：{reason}", errors=[reason])
    if not query:
        return AgentToolExecutionResult(ok=False, summary="web_site_search 需要非空搜索关键词")

    timeout_seconds = int(payload.get("timeout_seconds") or 20)
    search_mode = str(payload.get("search_mode") or "title")
    page_no = int(payload.get("page_no") or 1)
    page_size = int(payload.get("page_size") or 10)
    cache_key = _site_search_adapter_cache_key(site_url)
    config = _get_site_search_adapter(cache_key)
    cache_hit = config is not None
    adapter_refreshed = False
    adapter_stored = False

    def cache_metadata() -> dict[str, Any]:
        return {
            "hit": cache_hit,
            "refreshed": adapter_refreshed,
            "stored": adapter_stored,
            "ttlSeconds": _site_search_adapter_ttl_seconds(),
        }

    try:
        if config is None:
            config, search_page_url = await _discover_site_search_adapter(
                site_url,
                query=query,
                search_mode=search_mode,
                timeout_seconds=timeout_seconds,
            )
            adapter_stored = _cache_site_search_adapter(cache_key, config)
        else:
            search_page_url = _with_query_params(
                config["searchPageUrl"],
                {
                    "k": query,
                    "type": "1" if search_mode == "title" else "0",
                },
            )

        request_body = {
            "keyword": query,
            "firstCode": str(payload.get("category_code") or ""),
            "secondCode": str(payload.get("subcategory_code") or ""),
            "districtCode": [str(value) for value in list(payload.get("district_codes") or [])[:20]],
            "publishDateBegin": _date_to_millis(payload.get("published_after"), end_of_day=False),
            "publishDateEnd": _date_to_millis(payload.get("published_before"), end_of_day=True),
            "pageNo": page_no,
            "pageSize": page_size,
            "isTitleSearch": 1 if search_mode == "title" else 0,
            "order": "desc" if str(payload.get("order") or "latest") == "latest" else "asc",
        }
        page_data: dict[str, Any] | None = None
        failure_reason = ""
        failure_summary = ""
        failure_errors: list[str] | None = None

        for _ in range(2):
            search_endpoint = str(config.get("searchEndpoint") or "")
            if not search_endpoint:
                failure_reason = "search_adapter_not_found"
                failure_summary = "未在公开页面启动状态中发现可复现的站内搜索接口"
            else:
                api_result = await _web_api_fetch(
                    {
                        "url": search_endpoint,
                        "method": "POST",
                        "headers": {
                            "Content-Type": "application/json",
                            "Referer": search_page_url,
                        },
                        "json_body": request_body,
                        "timeout_seconds": timeout_seconds,
                        "max_chars": _MAX_API_RESPONSE_BYTES,
                    },
                    None,
                )
                if not api_result.ok:
                    failure_reason = "search_api_failed"
                    failure_summary = f"已发现站内搜索接口，但查询失败：{api_result.summary}"
                    failure_errors = api_result.errors
                else:
                    response_json = (api_result.data or {}).get("json")
                    candidate_page_data = (
                        response_json.get("result", {}).get("data")
                        if isinstance(response_json, dict) and isinstance(response_json.get("result"), dict)
                        else None
                    )
                    if isinstance(candidate_page_data, dict) and isinstance(candidate_page_data.get("data"), list):
                        page_data = candidate_page_data
                        break
                    failure_reason = "unexpected_search_response"
                    failure_summary = "站内搜索接口返回了无法识别的数据结构"
                    failure_errors = None

            if cache_hit and not adapter_refreshed:
                _evict_site_search_adapter(cache_key)
                adapter_refreshed = True
                config, search_page_url = await _discover_site_search_adapter(
                    site_url,
                    query=query,
                    search_mode=search_mode,
                    timeout_seconds=timeout_seconds,
                )
                adapter_stored = _cache_site_search_adapter(cache_key, config)
                continue
            break

        if page_data is None:
            return AgentToolExecutionResult(
                ok=False,
                summary=failure_summary or "站内搜索失败",
                data={
                    "siteUrl": site_url,
                    "searchPageUrl": search_page_url,
                    "searchEndpoint": str(config.get("searchEndpoint") or ""),
                    "adapterCache": cache_metadata(),
                    "quality": {
                        "level": "low",
                        "reason": failure_reason or "site_search_failed",
                        "browserRequired": False,
                    },
                },
                errors=failure_errors,
            )

        detail_base_url = str(config.get("detailBaseUrl") or "")
        results: list[dict[str, Any]] = []
        for item in page_data["data"][:page_size]:
            if not isinstance(item, dict):
                continue
            results.append(
                {
                    "title": _clean_search_fragment(item.get("title"), max_chars=300) or "未命名公告",
                    "url": _build_search_result_url(item, detail_base_url),
                    "content": _clean_search_fragment(item.get("content"), max_chars=600),
                    "publishedAt": _format_publish_date(item.get("publishDate")),
                    "districtName": str(item.get("districtName") or ""),
                    "category": _clean_search_fragment(item.get("pathName"), max_chars=200),
                    "projectCode": str(item.get("projectCode") or ""),
                    "projectName": _clean_search_fragment(item.get("projectName"), max_chars=300),
                    "articleId": str(item.get("articleId") or ""),
                }
            )

        total = int(page_data.get("total") or 0)
        quality = {
            "level": "high",
            "resultCount": len(results),
            "total": total,
            "browserRequired": False,
            "adapterSource": "memory_cache" if cache_hit and not adapter_refreshed else "embedded_initial_state",
            "adapterCache": cache_metadata(),
        }
        return AgentToolExecutionResult(
            ok=True,
            summary=f"已通过公开站内搜索接口查询“{query}”，找到 {total} 条，返回 {len(results)} 条",
            data={
                "siteUrl": site_url,
                "searchPageUrl": search_page_url,
                "searchEndpoint": search_endpoint,
                "query": query,
                "searchMode": search_mode,
                "pageNo": page_no,
                "pageSize": page_size,
                "total": total,
                "results": results,
                "adapterCache": cache_metadata(),
                "quality": quality,
            },
        )
    except (httpx.HTTPError, ValueError) as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"web_site_search 失败：{str(exc)[:200]}",
            data={
                "siteUrl": site_url,
                "adapterCache": cache_metadata(),
                "quality": {
                    "level": "low",
                    "reason": "site_search_http_error",
                    "browserRequired": False,
                },
            },
            errors=[str(exc)],
        )


def register_dynamic_web_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="browser_network_discover",
            title="发现动态页面数据接口",
            description=(
                "使用确定性的 Playwright 渲染 JavaScript 页面，返回可见正文、控制台错误和脱敏后的候选公开 JSON 接口；"
                "不执行点击、登录或提交操作。"
            ),
            category="browser",
            input_model=BrowserNetworkDiscoverInput,
            executor=_browser_network_discover,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="web_api_fetch",
            title="读取公开 JSON 接口",
            description=(
                "复现动态页面发现的公开 GET/POST JSON 接口；限制请求头、响应大小、重定向和本地/内网地址。"
            ),
            category="search",
            input_model=WebApiFetchInput,
            executor=_web_api_fetch,
            defer_loading=False,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="web_site_search",
            title="搜索动态网站公开内容",
            description=(
                "无需浏览器，从公开页面启动状态发现站内搜索页和 JSON 接口，按关键词、栏目、区划和日期查询结果；"
                "适用于 web_fetch 只有应用壳或浏览器工具连接失败的 JavaScript 网站。"
            ),
            category="search",
            input_model=WebSiteSearchInput,
            executor=_web_site_search,
            defer_loading=False,
        )
    )
