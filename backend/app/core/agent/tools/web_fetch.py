"""Lightweight webpage fetch tool for agent grounding.

`web_search` discovers candidate URLs. `web_fetch` opens selected URLs and
returns cleaned text snippets so the agent is not limited to search summaries.
"""

from __future__ import annotations

import html
import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class WebFetchInput(BaseModel):
    url: str = Field(description="要读取的网页 URL，仅支持 http/https")
    max_chars: int = Field(default=12000, alias="maxChars", ge=1000, le=30000, description="返回正文最大字符数")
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
) -> dict[str, Any]:
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", text))
    ascii_word_count = len(re.findall(r"[A-Za-z]{3,}", text))
    text_chars = len(text)
    long_token_count = len(re.findall(r"\S{300,}", text))
    if javascript_shell:
        level = "low"
    elif text_chars >= 1000 and long_token_count == 0:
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


async def _web_fetch(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    del session
    url = str(payload.get("url") or "").strip()
    max_chars = int(payload.get("max_chars") or payload.get("maxChars") or 12000)
    timeout_seconds = int(payload.get("timeout_seconds") or payload.get("timeoutSeconds") or 12)

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return AgentToolExecutionResult(ok=False, summary="web_fetch 仅支持完整的 http/https URL")
    if _is_private_host(parsed.hostname or ""):
        return AgentToolExecutionResult(
            ok=False,
            summary="web_fetch 拒绝访问本地或内网地址",
            errors=["URL host resolves to a private, loopback, local, multicast, or reserved address"],
        )

    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=True,
            max_redirects=5,
            transport=httpx.AsyncHTTPTransport(proxy=None),
            headers={
                "User-Agent": "QianzhiAgent/1.0 (+web_fetch)",
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
            },
        ) as client:
            response = await client.get(url)
        content_type = response.headers.get("content-type", "")
        final_url = str(response.url)
        if response.status_code >= 400:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"web_fetch 请求失败：HTTP {response.status_code}",
                data={"url": url, "finalUrl": final_url, "statusCode": response.status_code},
            )
        is_supported_text = any(
            marker in content_type
            for marker in ("text/html", "text/plain", "application/xhtml")
        )
        if not is_supported_text:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"web_fetch 不支持该内容类型：{content_type or 'unknown'}",
                data={"url": url, "finalUrl": final_url, "contentType": content_type},
            )

        raw_text, encoding = _decode_response_text(response)
        title, text = _clean_html_text(raw_text)
        content_signals = _analyze_static_content(raw_text, text)
        javascript_shell = bool(content_signals["requiresBrowser"])
        quality = _score_fetch_quality(
            text,
            title,
            javascript_shell=javascript_shell,
            content_signals=content_signals,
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
                    "finalUrl": final_url,
                    "title": title,
                    "contentType": content_type,
                    "encoding": encoding,
                    "quality": quality,
                    "text": text,
                    "textChars": len(text),
                    "rawTextChars": len(text),
                    "requiresBrowser": True,
                },
                errors=None,
            )
        truncated = len(text) > max_chars
        clipped = text[:max_chars]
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
                "finalUrl": final_url,
                "title": title,
                "contentType": content_type,
                "encoding": encoding,
                "quality": quality,
                "text": clipped,
                "textChars": len(clipped),
                "rawTextChars": len(text),
                "truncated": truncated,
            },
            errors=None,
        )
    except Exception as exc:
        return AgentToolExecutionResult(ok=False, summary=f"web_fetch 失败：{str(exc)[:200]}", errors=[str(exc)])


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
