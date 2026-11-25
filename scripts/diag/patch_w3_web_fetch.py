"""FR 10/W3 patch: rewrite web_fetch as single-attempt + bounded retry (one-off tool)."""
from pathlib import Path

p = Path("backend/app/core/agent/tools/web_fetch.py")
s = p.read_text(encoding="utf-8")

s = s.replace(
    """import html
import ipaddress
import re
import socket""",
    """import asyncio
import html
import ipaddress
import re
import socket""",
)

start = s.index("async def _web_fetch(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:")
end = s.index("def register_web_fetch_tools")

new_body = '''_FETCH_RETRY_BACKOFF_SECONDS = 0.6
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


class _FetchFailureSignal(Exception):
    """已分类失败的进程内信号：携带构造好的失败结果，由重试层决定返回或再试。"""

    def __init__(self, result: AgentToolExecutionResult) -> None:
        super().__init__(result.summary)
        self.result = result


def _is_retryable_failure(result: AgentToolExecutionResult) -> bool:
    data = result.data or {}
    return bool(data.get("recoverable")) and data.get("errorCode") in _RETRYABLE_FETCH_CODES


async def _download_once(url: str, timeout_seconds: int) -> tuple[bytes, httpx.Response]:
    """单次抓取（含重定向链与安全校验），返回 (raw_bytes, response)。

    分类失败以 _FetchFailureSignal 抛出（携带已构造结果）；HTTP 层之外的安全
    语义（内网判定/重定向目标校验）都在此层完成，重试层无需重复。
    """
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise _FetchFailureSignal(fetch_failure("invalid_url", stage=STAGE_VALIDATE, url=url))
    # DNS 解析（含内网判定）移出事件循环：socket.getaddrinfo 是阻塞调用
    if await asyncio.to_thread(_is_private_host, parsed.hostname or ""):
        raise _FetchFailureSignal(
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
                    raise _FetchFailureSignal(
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
                            raise _FetchFailureSignal(
                                fetch_failure("redirect_loop", stage=STAGE_REDIRECT, url=url, final_url=current_url)
                            )
                        current_url = urljoin(str(response.url), location)
                        continue
                    declared_length = response.headers.get("content-length")
                    if declared_length and declared_length.isdigit() and int(declared_length) > MAX_RESPONSE_BYTES:
                        raise _FetchFailureSignal(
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
                            raise _FetchFailureSignal(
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
        raise _FetchFailureSignal(fetch_failure(code, stage=STAGE_DNS_CONNECT, url=url)) from exc
    except httpx.ConnectError as exc:
        cause_text = (str(getattr(exc, "__cause__", None) or "") + str(exc)).lower()
        code = "tls_error" if ("ssl" in cause_text or "certificate" in cause_text) else "connect_error"
        stage = STAGE_TLS if code == "tls_error" else STAGE_DNS_CONNECT
        raise _FetchFailureSignal(
            fetch_failure(code, stage=stage, url=url, summary_detail=str(exc)[:160])
        ) from exc
    except httpx.RequestError as exc:
        detail = type(exc).__name__.removesuffix("Error").lower() or "request_error"
        raise _FetchFailureSignal(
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
        except _FetchFailureSignal as signal:
            if attempt + 1 < _FETCH_MAX_ATTEMPTS and _is_retryable_failure(signal.result):
                await asyncio.sleep(_FETCH_RETRY_BACKOFF_SECONDS)
                continue
            return signal.result

    final_url = str(response.url)
    status_code = response.status_code
    content_type = response.headers.get("content-type", "")
    if status_code >= 400:
        reason = classify_http_status(status_code)
        return fetch_failure(
            reason.code,
            stage=STAGE_STATUS,
            url=url,
            final_url=final_url,
            status_code=status_code,
        )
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


'''

s = s[:start] + new_body + s[end:]
p.write_text(s, encoding="utf-8")
print("rewritten ok")
