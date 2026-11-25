"""Lightweight webpage fetch tool for agent grounding.

`web_search` discovers candidate URLs. `web_fetch` opens selected URLs and
returns cleaned text snippets so the agent is not limited to search summaries.
"""

from __future__ import annotations

import asyncio
import html
import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from pydantic import BaseModel, Field
from trafilatura import bare_extraction, extract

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

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5


class WebFetchInput(BaseModel):
    url: str = Field(description="要读取的网页 URL，仅支持 http/https")
    max_chars: int = Field(default=12000, alias="maxChars", ge=1000, le=30000, description="返回正文最大字符数")
    cursor: int = Field(default=0, ge=0, description="长页面续读位置，使用上次返回的 nextCursor")
    timeout_seconds: int = Field(default=12, alias="timeoutSeconds", ge=3, le=30, description="请求超时时间")


def _is_private_host(hostname: str) -> bool:
    if not hostname:
        return True
    lowered = hostname.lower()
    if lowered in {"localhost", "localhost.localdomain"} or lowered.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(lowered)
        return not ip.is_global
    except ValueError:
        pass
    try:
        addresses = socket.getaddrinfo(lowered, None)
    except socket.gaierror:
        return False
    saw_address = False
    for item in addresses:
        raw_ip = item[4][0]
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        saw_address = True
        if ip.is_global:
            return False
    return saw_address


def _clean_html_text(markup: str) -> tuple[str, str]:
    title = ""
    title_match = re.search(r"<title[^>]*>(.*?)</title>", markup, flags=re.IGNORECASE | re.DOTALL)
    if title_match:
        title = html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip()

    text = re.sub(
        r"(?is)<(script|style|noscript|svg|canvas|iframe|form|nav|footer|header|aside)[^>]*>.*?</\1>",
        " ",
        markup,
    )
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</(p|div|section|article|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    lines = [_drop_noisy_line(line.strip()) for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)
    return title, text.strip()


def _extract_structured_content(markup: str, url: str) -> dict[str, Any]:
    """Extract the main document while retaining a broad-text fallback."""
    fallback_title, fallback_text = _clean_html_text(markup)
    document = None
    try:
        document = bare_extraction(
            markup,
            url=url,
            with_metadata=True,
            include_comments=False,
            include_tables=True,
            include_links=True,
            favor_recall=True,
        )
        main_text = str(document.text or "").strip() if document else ""
        markdown = extract(
            markup,
            url=url,
            output_format="markdown",
            include_comments=False,
            include_tables=True,
            include_links=True,
            favor_recall=True,
        ) or ""
        metadata = {
            "author": document.author,
            "publishedAt": document.date,
            "description": document.description,
            "siteName": document.sitename,
            "language": document.language,
            "canonicalUrl": document.url,
            "pageType": document.pagetype,
        } if document else {}
        metadata = {key: value for key, value in metadata.items() if value not in (None, "", [])}
    except Exception:
        main_text = ""
        markdown = ""
        metadata = {}

    extraction_method = "trafilatura" if main_text else "fallback_html_text"
    selected_text = main_text or fallback_text
    return {
        "title": str(metadata.get("title") or (document.title if document else "") or fallback_title).strip(),
        "text": selected_text,
        "markdown": markdown.strip(),
        "metadata": metadata,
        "sections": _split_markdown_sections(markdown),
        "fallbackText": fallback_text,
        "extractionMethod": extraction_method,
    }


def _split_markdown_sections(markdown: str, *, max_sections: int = 100) -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    heading = ""
    body: list[str] = []
    for line in markdown.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match:
            if body or heading:
                sections.append({"heading": heading, "text": "\n".join(body).strip()})
            heading = match.group(2).strip()
            body = []
        else:
            body.append(line)
        if len(sections) >= max_sections:
            break
    if (body or heading) and len(sections) < max_sections:
        sections.append({"heading": heading, "text": "\n".join(body).strip()})
    return [section for section in sections if section["heading"] or section["text"]]


def _content_quality_metrics(main_text: str, fallback_text: str, markup: str) -> dict[str, float]:
    fallback_chars = max(1, len(fallback_text))
    main_ratio = min(1.0, len(main_text) / fallback_chars)
    anchor_markup = " ".join(re.findall(r"(?is)<a\b[^>]*>(.*?)</a>", markup))
    _, anchor_text = _clean_html_text(anchor_markup)
    link_ratio = min(1.0, len(anchor_text) / fallback_chars)
    noisy_markup = " ".join(
        re.findall(r"(?is)<(?:nav|footer|header|aside)\b[^>]*>(.*?)</(?:nav|footer|header|aside)>", markup)
    )
    _, noisy_text = _clean_html_text(noisy_markup)
    navigation_ratio = min(1.0, len(noisy_text) / fallback_chars)
    lines = [re.sub(r"\s+", " ", line).strip() for line in main_text.splitlines() if line.strip()]
    duplicate_ratio = 0.0 if not lines else 1.0 - (len(set(lines)) / len(lines))
    return {
        "mainContentRatio": round(main_ratio, 4),
        "linkTextRatio": round(link_ratio, 4),
        "navigationRatio": round(navigation_ratio, 4),
        "duplicateLineRatio": round(duplicate_ratio, 4),
    }


def _drop_noisy_line(line: str) -> str:
    if len(line) < 300:
        return line
    compact = re.sub(r"\s+", "", line)
    if not compact:
        return ""
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", compact))
    punctuation_count = len(re.findall(r"[，。！？、；：,.!?;:]", compact))
    base64ish_count = len(re.findall(r"[A-Za-z0-9+/=]", compact))
    base64ish_ratio = base64ish_count / max(1, len(compact))
    # Drop packed scripts, base64 blobs, and serialized payloads that leaked out
    # of dynamic pages after tag stripping.
    if len(compact) > 800 and base64ish_ratio > 0.85 and cjk_count < 20 and punctuation_count < 20:
        return ""
    return line


_LOADING_MARKER_RE = re.compile(
    r"(?i)(?:数据|内容|列表|图表|页面|results?)?\s*(?:正在)?加载中(?:\.{0,3}|…)?"
    r"|loading(?:\.{0,3}|…)?|please\s+wait"
)
_EMPTY_LABELED_VALUE_RE = re.compile(
    r"(?m)(?:^|[\s|])[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9（）()/%·_\-]{0,20}"
    r"\s*[:：]\s*(?:-{1,4}|[—–]+|暂无(?:数据)?|N/?A|null)"
    r"(?=\s|$|[|,，;；)])",
    flags=re.IGNORECASE,
)
_ISOLATED_PLACEHOLDER_RE = re.compile(r"(?<![\w])(?:-{1,4}|[—–]+)(?![\w])")
_DYNAMIC_MARKER_RE = re.compile(
    r"(?i)__NEXT_DATA__|__NUXT__|webpack|vite|react|vue|data-v-[\w-]+|ng-app"
    r"|XMLHttpRequest|axios|fetch\s*\(|skeleton|data-loading"
)


def _analyze_static_content(markup: str, text: str) -> dict[str, Any]:
    """Return domain-neutral signals that static HTML is only a data-loading shell."""
    stripped_text = text.strip()
    script_count = len(re.findall(r"<script\b", markup, flags=re.IGNORECASE))
    root_container = bool(
        re.search(r"<(?:div|main)[^>]+(?:id|data-[\w-]+)=['\"](?:app|root|__next)['\"]", markup, flags=re.IGNORECASE)
    )
    dynamic_marker_count = len(_DYNAMIC_MARKER_RE.findall(markup))
    loading_marker_count = len(_LOADING_MARKER_RE.findall(stripped_text))
    empty_labeled_value_count = len(_EMPTY_LABELED_VALUE_RE.findall(stripped_text))
    isolated_placeholder_count = len(_ISOLATED_PLACEHOLDER_RE.findall(stripped_text))

    short_application_shell = (
        len(stripped_text) < 300
        and script_count >= 2
        and (root_container or dynamic_marker_count > 0)
    )
    incomplete_data_signals = (
        loading_marker_count >= 2
        or empty_labeled_value_count >= 4
        or isolated_placeholder_count >= 12
    )
    dynamic_data_shell = (
        incomplete_data_signals
        and script_count >= 2
        and (root_container or dynamic_marker_count > 0 or script_count >= 5)
    )
    return {
        "scriptCount": script_count,
        "rootContainer": root_container,
        "dynamicMarkerCount": dynamic_marker_count,
        "loadingMarkerCount": loading_marker_count,
        "emptyLabeledValueCount": empty_labeled_value_count,
        "isolatedPlaceholderCount": isolated_placeholder_count,
        "shortApplicationShell": short_application_shell,
        "dynamicDataShell": dynamic_data_shell,
        "contentCompleteness": "low" if short_application_shell or dynamic_data_shell else "unknown",
        "requiresBrowser": short_application_shell or dynamic_data_shell,
    }


def _looks_like_javascript_shell(markup: str, text: str) -> bool:
    """Detect short SPAs and longer templates whose actual data is still missing."""
    return bool(_analyze_static_content(markup, text)["requiresBrowser"])


def _score_fetch_quality(
    text: str,
    title: str,
    *,
    javascript_shell: bool = False,
    content_signals: dict[str, Any] | None = None,
    extraction_metrics: dict[str, float] | None = None,
) -> dict[str, Any]:
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", text))
    ascii_word_count = len(re.findall(r"[A-Za-z]{3,}", text))
    text_chars = len(text)
    long_token_count = len(re.findall(r"\S{300,}", text))
    metrics = extraction_metrics or {}
    main_content_ratio = metrics.get("mainContentRatio", 1.0)
    link_text_ratio = metrics.get("linkTextRatio", 0.0)
    navigation_ratio = metrics.get("navigationRatio", 0.0)
    duplicate_ratio = metrics.get("duplicateLineRatio", 0.0)
    noisy_page = link_text_ratio > 0.45 or navigation_ratio > 0.35 or duplicate_ratio > 0.45
    weak_main_content = text_chars >= 300 and main_content_ratio < 0.25
    if javascript_shell:
        level = "low"
    elif text_chars >= 1000 and long_token_count == 0 and not noisy_page and not weak_main_content:
        level = "high"
    elif text_chars >= 300 and long_token_count <= 1:
        level = "medium"
    else:
        level = "low"
    reasons: list[str] = []
    if text_chars < 300:
        reasons.append("too_short")
    if long_token_count:
        reasons.append("noisy_long_tokens")
    if not title and text_chars < 1000:
        reasons.append("missing_title")
    if javascript_shell:
        reasons.append("javascript_rendering_required")
        if content_signals and content_signals.get("dynamicDataShell"):
            reasons.append("dynamic_content_incomplete")
        if content_signals and content_signals.get("loadingMarkerCount", 0):
            reasons.append("loading_placeholders")
        if content_signals and content_signals.get("emptyLabeledValueCount", 0):
            reasons.append("empty_labeled_values")
    if noisy_page:
        reasons.append("navigation_or_link_noise")
    if weak_main_content:
        reasons.append("weak_main_content")
    return {
        "level": level,
        "textChars": text_chars,
        "cjkChars": cjk_count,
        "asciiWords": ascii_word_count,
        "longTokenCount": long_token_count,
        "reasons": reasons,
        "requiresBrowser": javascript_shell,
        "contentCompleteness": (
            content_signals.get("contentCompleteness", "unknown")
            if content_signals
            else ("low" if javascript_shell else "unknown")
        ),
        "signals": content_signals or {},
        "metrics": metrics,
    }


def _decode_response_text(response: httpx.Response) -> tuple[str, str]:
    raw = response.content or b""
    candidates: list[str] = []
    if response.encoding:
        candidates.append(response.encoding)

    head = raw[:4096].decode("ascii", errors="ignore")
    meta_match = re.search(r"charset\s*=\s*['\"]?([a-zA-Z0-9_\-]+)", head, flags=re.IGNORECASE)
    if meta_match:
        candidates.append(meta_match.group(1))

    candidates.extend(["utf-8", "gb18030", "gbk", "big5"])
    seen: set[str] = set()
    best_text = ""
    best_encoding = "utf-8"
    best_score = -10**9
    for encoding in candidates:
        normalized = encoding.strip().lower()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        try:
            text = raw.decode(normalized, errors="replace")
        except LookupError:
            continue
        replacement_count = text.count("\ufffd")
        mojibake_count = sum(text.count(ch) for ch in ("Ã", "Â", "Ð", "Ñ", "�"))
        cjk_count = len(re.findall(r"[\u4e00-\u9fff]", text))
        ascii_printable = len(re.findall(r"[A-Za-z0-9]", text))
        score = (cjk_count * 4) + ascii_printable - (replacement_count * 80) - (mojibake_count * 30)
        if score > best_score:
            best_score = score
            best_text = text
            best_encoding = normalized
    return best_text, best_encoding


_FETCH_RETRY_BACKOFF_SECONDS = 0.6
_FETCH_MAX_ATTEMPTS = 2
_RETRYABLE_FETCH_CODES = {
    "http_rate_limited",
    "http_server_error",
    "connect_timeout",
    "read_timeout",
    "pool_timeout",
    "request_timeout",
    "tls_error",
    "connect_error",
    "request_error",
}


class FetchFailureSignalError(Exception):
    """已分类失败的进程内信号：携带构造好的失败结果，由重试层决定返回或再试。"""

    def __init__(self, result: AgentToolExecutionResult) -> None:
        super().__init__(result.summary)
        self.result = result


def _is_retryable_failure(result: AgentToolExecutionResult) -> bool:
    data = result.data or {}
    return bool(data.get("recoverable")) and data.get("errorCode") in _RETRYABLE_FETCH_CODES


async def _download_once(url: str, timeout_seconds: int) -> tuple[bytes, httpx.Response]:
    """单次抓取（含重定向链与安全校验），返回 (raw_bytes, response)。

    分类失败以 FetchFailureSignalError 抛出（携带已构造结果）；HTTP 层之外的安全
    语义（内网判定/重定向目标校验）都在此层完成，重试层无需重复。
    """
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise FetchFailureSignalError(fetch_failure("invalid_url", stage=STAGE_VALIDATE, url=url))
    # DNS 解析（含内网判定）移出事件循环：socket.getaddrinfo 是阻塞调用
    if await asyncio.to_thread(_is_private_host, parsed.hostname or ""):
        raise FetchFailureSignalError(
            fetch_failure(
                "private_host_blocked",
                stage=STAGE_VALIDATE,
                url=url,
                errors=["URL host resolves to a private, loopback, local, multicast, or reserved address"],
            )
        )
    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=False,
            transport=httpx.AsyncHTTPTransport(proxy=None),
            headers={
                "User-Agent": "QianzhiAgent/1.0 (+web_fetch)",
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
            },
        ) as client:
            current_url = url
            response: httpx.Response | None = None
            raw_content = b""
            for redirect_count in range(MAX_REDIRECTS + 1):
                current_parsed = urlparse(current_url)
                if (
                    current_parsed.scheme not in {"http", "https"}
                    or not current_parsed.netloc
                    or await asyncio.to_thread(_is_private_host, current_parsed.hostname or "")
                ):
                    raise FetchFailureSignalError(
                        fetch_failure(
                            "redirect_insecure",
                            stage=STAGE_REDIRECT,
                            url=url,
                            final_url=current_url,
                            errors=["Redirect target is not a public HTTP/HTTPS address"],
                        )
                    )
                async with client.stream("GET", current_url) as streamed_response:
                    response = streamed_response
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            break
                        if redirect_count >= MAX_REDIRECTS:
                            raise FetchFailureSignalError(
                                fetch_failure("redirect_loop", stage=STAGE_REDIRECT, url=url, final_url=current_url)
                            )
                        current_url = urljoin(str(response.url), location)
                        continue
                    declared_length = response.headers.get("content-length")
                    if declared_length and declared_length.isdigit() and int(declared_length) > MAX_RESPONSE_BYTES:
                        raise FetchFailureSignalError(
                            fetch_failure(
                                "response_too_large",
                                stage=STAGE_READ,
                                url=url,
                                final_url=str(response.url),
                                max_response_bytes=MAX_RESPONSE_BYTES,
                            )
                        )
                    chunks: list[bytes] = []
                    downloaded = 0
                    async for chunk in response.aiter_bytes():
                        downloaded += len(chunk)
                        if downloaded > MAX_RESPONSE_BYTES:
                            raise FetchFailureSignalError(
                                fetch_failure(
                                    "response_too_large",
                                    stage=STAGE_READ,
                                    url=url,
                                    final_url=str(response.url),
                                    max_response_bytes=MAX_RESPONSE_BYTES,
                                )
                            )
                        chunks.append(chunk)
                    raw_content = b"".join(chunks)
                    break
            if response is None:
                raise RuntimeError("No HTTP response received")
        if response.status_code >= 400:
            reason = classify_http_status(response.status_code)
            raise FetchFailureSignalError(
                fetch_failure(
                    reason.code,
                    stage=STAGE_STATUS,
                    url=url,
                    final_url=str(response.url),
                    status_code=response.status_code,
                )
            )
        return raw_content, response
    except httpx.TimeoutException as exc:
        if isinstance(exc, httpx.ConnectTimeout):
            code = "connect_timeout"
        elif isinstance(exc, httpx.ReadTimeout):
            code = "read_timeout"
        elif isinstance(exc, httpx.PoolTimeout):
            code = "pool_timeout"
        else:
            code = "request_timeout"
        raise FetchFailureSignalError(fetch_failure(code, stage=STAGE_DNS_CONNECT, url=url)) from exc
    except httpx.ConnectError as exc:
        cause_text = (str(getattr(exc, "__cause__", None) or "") + str(exc)).lower()
        code = "tls_error" if ("ssl" in cause_text or "certificate" in cause_text) else "connect_error"
        stage = STAGE_TLS if code == "tls_error" else STAGE_DNS_CONNECT
        raise FetchFailureSignalError(
            fetch_failure(code, stage=stage, url=url, summary_detail=str(exc)[:160])
        ) from exc
    except httpx.RequestError as exc:
        detail = type(exc).__name__.removesuffix("Error").lower() or "request_error"
        raise FetchFailureSignalError(
            fetch_failure("request_error", stage=STAGE_DNS_CONNECT, url=url, summary_detail=detail)
        ) from exc


async def _web_fetch(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    del session
    url = str(payload.get("url") or "").strip()
    max_chars = int(payload.get("max_chars") or payload.get("maxChars") or 12000)
    cursor = max(0, int(payload.get("cursor") or 0))
    timeout_seconds = int(payload.get("timeout_seconds") or payload.get("timeoutSeconds") or 12)

    # 10/W3：可重试失败（429/5xx/超时/连接类）GET 有界重试一次，固定短退避
    raw_content = b""
    response: httpx.Response | None = None
    for attempt in range(_FETCH_MAX_ATTEMPTS):
        try:
            raw_content, response = await _download_once(url, timeout_seconds)
            break
        except FetchFailureSignalError as signal:
            if attempt + 1 < _FETCH_MAX_ATTEMPTS and _is_retryable_failure(signal.result):
                await asyncio.sleep(_FETCH_RETRY_BACKOFF_SECONDS)
                continue
            return signal.result

    final_url = str(response.url)
    status_code = response.status_code
    content_type = response.headers.get("content-type", "")
    is_supported_text = any(
        marker in content_type
        for marker in ("text/html", "text/plain", "application/xhtml")
    )
    if not is_supported_text:
        return fetch_failure(
            "unsupported_content_type",
            stage=STAGE_DECODE,
            url=url,
            final_url=final_url,
            content_type=content_type,
        )

    decoded_headers = {
        key: value
        for key, value in response.headers.items()
        if key.lower() not in {"content-encoding", "content-length"}
    }
    buffered_response = httpx.Response(
        status_code=status_code,
        headers=decoded_headers,
        content=raw_content,
        request=httpx.Request("GET", final_url),
    )
    raw_text, encoding = _decode_response_text(buffered_response)
    extracted = _extract_structured_content(raw_text, final_url)
    title = extracted["title"]
    main_text = extracted["text"]
    fallback_text = extracted["fallbackText"]
    content_signals = _analyze_static_content(raw_text, fallback_text)
    javascript_shell = bool(content_signals["requiresBrowser"])
    extraction_metrics = _content_quality_metrics(main_text, fallback_text, raw_text)
    preserve_broad_text = (
        javascript_shell
        or extraction_metrics["mainContentRatio"] < 0.25
        or extraction_metrics["linkTextRatio"] > 0.45
    )
    text = fallback_text if preserve_broad_text else main_text
    if preserve_broad_text:
        fallback_title, _ = _clean_html_text(raw_text)
        title = fallback_title or title
    quality = _score_fetch_quality(
        text,
        title,
        javascript_shell=javascript_shell,
        content_signals=content_signals,
        extraction_metrics=extraction_metrics,
    )
    if javascript_shell:
        return AgentToolExecutionResult(
            ok=True,
            summary=(
                f"已读取网页 {title or final_url} 的静态内容，但检测到动态加载或空值占位信号；"
                "这些信号仅表示静态提取可能不完整，请结合任务判断是否使用 "
                "browser_network_discover 获取渲染正文和候选公开数据接口。"
            ),
            data={
                "url": url,
                "urlFingerprint": url_fingerprint(url),
                "finalUrl": final_url,
                "title": title,
                "contentType": content_type,
                "encoding": encoding,
                "quality": quality,
                "text": text,
                "mainText": main_text,
                "fallbackText": fallback_text,
                "markdown": extracted["markdown"],
                "metadata": extracted["metadata"],
                "sections": extracted["sections"],
                "extractionMethod": extracted["extractionMethod"],
                "textChars": len(text),
                "rawTextChars": len(text),
                "requiresBrowser": True,
            },
            errors=None,
        )
    clipped = text[cursor:cursor + max_chars]
    truncated = cursor + len(clipped) < len(text)
    markdown = extracted["markdown"]
    clipped_markdown = markdown[cursor:cursor + max_chars]
    summary_title = f"《{title[:60]}》" if title else final_url
    quality_note = f"，正文质量 {quality['level']}"
    return AgentToolExecutionResult(
        ok=True,
        summary=(
            f"已读取网页正文 {summary_title}，返回 {len(clipped)} 字符{quality_note}"
            + ("（已截断）" if truncated else "")
        ),
        data={
            "url": url,
            "urlFingerprint": url_fingerprint(url),
            "finalUrl": final_url,
            "title": title,
            "contentType": content_type,
            "encoding": encoding,
            "quality": quality,
            "text": clipped,
            "mainText": main_text[cursor:cursor + max_chars],
            "fallbackText": fallback_text[cursor:cursor + max_chars],
            "markdown": clipped_markdown,
            "metadata": extracted["metadata"],
            "sections": extracted["sections"],
            "extractionMethod": extracted["extractionMethod"],
            "textChars": len(clipped),
            "rawTextChars": len(text),
            "truncated": truncated,
            "totalChars": len(text),
            "returnedChars": len(clipped),
            "cursor": cursor,
            "nextCursor": cursor + len(clipped) if truncated else None,
        },
        errors=None,
    )


def register_web_fetch_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="web_fetch",
            title="读取网页正文",
            description="读取指定 URL 的网页正文，返回清洗后的页面文本。通常在 web_search 找到候选 URL 后调用。",
            category="search",
            input_model=WebFetchInput,
            executor=_web_fetch,
            defer_loading=False,
        )
    )
