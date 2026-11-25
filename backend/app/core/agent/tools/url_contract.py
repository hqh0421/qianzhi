"""搜索候选与详情抓取的 URL 契约（模块 10 W2）。

验收口径（10/W2）：候选可校验 / 可追踪 / 可去重。

- **可校验**：``validate_candidate_url`` 在进入候选池前拒绝 scheme/长度/控制
  字符不合格的 URL；
- **可追踪**：``url_fingerprint`` = 规范化 URL 的 SHA256 前 16 位，search 输出
  与 fetch 输入/输出携带同一指纹，跨工具可关联（审计、失败归因、W1 原因码
  串联）；
- **可去重**：``normalize_url`` 剥离 fragment 与常见追踪参数、host 小写、去默
  认端口、收尾斜杠，同一文章的不同 tracking 变体折叠为同一指纹。

规范化口径（保守，只剥确定无语义的成分）：fragment 全剥；query 只剥 TRACKING
_PARAMS 清单内参数（业务参数一概保留、原序不变）；path 除根路径外去尾斜杠。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

#: 常见追踪参数（小写比对）。保守清单：统计/归因类，剥掉不改变页面语义。
TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "spm",
    "scm",
    "share_token",
    "share_medium",
    "vd_source",
    "vd_revision",
    "fr",
    "fr2",
    "ref_src",
    "ref_url",
    "igshid",
    "fbclid",
    "gclid",
    "yclid",
    "_ga",
    "mc_cid",
    "mc_eid",
}

MAX_CANDIDATE_URL_LENGTH = 2048
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def normalize_url(url: str) -> str:
    """规范化候选 URL：host 小写、剥 fragment、剥追踪参数、收尾斜杠归一。"""
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    host = parts.netloc.lower()
    # 去默认端口（:80 for http, :443 for https）
    if scheme == "http" and host.endswith(":80"):
        host = host[:-3]
    elif scheme == "https" and host.endswith(":443"):
        host = host[:-4]
    path = parts.path or ""
    if path.endswith("/") and path != "/":
        path = path.rstrip("/")
    # query：剥追踪参数，其余保持原序与原值
    kept = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMS
    ]
    query = urlencode(kept)
    return urlunsplit((scheme, host, path, query, ""))


def url_fingerprint(url: str) -> str:
    """规范化 URL 的 SHA256 前 16 位：去重键 + 跨工具追踪 id。"""
    normalized = normalize_url(url)
    if not normalized:
        return ""
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def validate_candidate_url(url: str) -> tuple[bool, str]:
    """候选入池校验：(True, "") 或 (False, 原因)。scheme/长度/控制字符口径。"""
    raw = (url or "").strip()
    if not raw:
        return False, "空 URL"
    if _CONTROL_CHARS_RE.search(raw):
        return False, "URL 包含控制字符"
    if len(raw) > MAX_CANDIDATE_URL_LENGTH:
        return False, f"URL 超过 {MAX_CANDIDATE_URL_LENGTH} 字符上限"
    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return False, "仅支持完整的 http/https URL"
    return True, ""


def dedupe_by_fingerprint(
    items: list[dict[str, Any]],
    *,
    url_key: str = "url",
    fingerprint_key: str = "urlFingerprint",
) -> tuple[list[dict[str, Any]], int]:
    """按指纹去重（就地回填 fingerprint 键）；保持原序（排名优先语义由调用方排序后调用）。"""
    seen: set[str] = set()
    kept: list[dict[str, Any]] = []
    removed = 0
    for item in items:
        source_url = str(item.get(url_key) or "")
        fingerprint = url_fingerprint(source_url)
        if fingerprint and fingerprint in seen:
            removed += 1
            continue
        if fingerprint:
            seen.add(fingerprint)
        item[fingerprint_key] = fingerprint
        item[url_key] = normalize_url(source_url) or source_url
        kept.append(item)
    return kept, removed
