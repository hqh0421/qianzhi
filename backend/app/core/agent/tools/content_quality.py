"""统一正文质量评分与确定性升级门（模块 10 W4）。

目标（10/W4 验收口径）：
- 统一正文质量评分：web_fetch 静态正文、browser_network_discover 渲染正文、
  web_api_fetch JSON 输出共用同一套 level/阈值/理由口径，不再各工具自定标准。
- 低质量或 JS 壳按确定性顺序升级：``escalation_gate`` 是唯一裁决点，输出稳定
  升级理由码 + 证据（quality 快照），由 web_retrieve 留痕到 ``route.escalations``。
- 不把空壳页面标成成功：升级链全部走完仍无有效正文时，编排层以稳定失败码
  ``content_extraction_failed``（fetch_errors 登记的永久码）收口。

升级理由码口径（稳定枚举，只增不改）：
- ``javascript_render_required``：静态 HTML 命中 JS 应用壳/数据加载壳信号。
- ``low_quality_extraction``：静态提取成功但正文质量 level=low（过短/噪声主导），
  未命中 JS 壳信号也值得升级——同属确定性动态信号之外的质量缺口。
- ``search_adapter_not_found`` / ``ui_state_required``：站内搜索/交互态缺口（既有码透传）。
"""

from __future__ import annotations

import re
from typing import Any

QUALITY_HIGH = "high"
QUALITY_MEDIUM = "medium"
QUALITY_LOW = "low"

#: 升级链的阶段标识（route.escalations[].to 使用，稳定枚举）
ESCALATION_TARGET_SITE_API = "site_api"
ESCALATION_TARGET_BROWSER_DISCOVERY = "browser_discovery"
ESCALATION_TARGET_READ_ONLY_RPA = "read_only_rpa"

ESCALATION_JAVASCRIPT_SHELL = "javascript_render_required"
ESCALATION_LOW_QUALITY = "low_quality_extraction"

_SITE_SEARCH_ESCALATION_REASONS = frozenset({"search_adapter_not_found", "ui_state_required"})

_LONG_TOKEN_RE = re.compile(r"\S{300,}")
_CJK_RE = re.compile(r"[一-鿿]")
_ASCII_WORD_RE = re.compile(r"[A-Za-z]{3,}")


def _count_text_stats(text: str) -> dict[str, int]:
    return {
        "textChars": len(text),
        "cjkChars": len(_CJK_RE.findall(text)),
        "asciiWords": len(_ASCII_WORD_RE.findall(text)),
        "longTokenCount": len(_LONG_TOKEN_RE.findall(text)),
    }


def score_text_content(
    text: str,
    title: str = "",
    *,
    javascript_shell: bool = False,
    content_signals: dict[str, Any] | None = None,
    extraction_metrics: dict[str, float] | None = None,
    source: str = "static_html",
) -> dict[str, Any]:
    """统一正文质量评分（静态/渲染正文共用）。

    level 判定与既有 web_fetch 口径一致（不回改历史行为），新增 ``source`` 与
    ``score``（0-100 观测分，供指标聚合与 W5 展示）。
    """
    stats = _count_text_stats(text)
    text_chars = stats["textChars"]
    long_token_count = stats["longTokenCount"]
    metrics = extraction_metrics or {}
    main_content_ratio = metrics.get("mainContentRatio", 1.0)
    link_text_ratio = metrics.get("linkTextRatio", 0.0)
    navigation_ratio = metrics.get("navigationRatio", 0.0)
    duplicate_ratio = metrics.get("duplicateLineRatio", 0.0)
    noisy_page = link_text_ratio > 0.45 or navigation_ratio > 0.35 or duplicate_ratio > 0.45
    weak_main_content = text_chars >= 300 and main_content_ratio < 0.25
    if javascript_shell:
        level = QUALITY_LOW
    elif text_chars >= 1000 and long_token_count == 0 and not noisy_page and not weak_main_content:
        level = QUALITY_HIGH
    elif text_chars >= 300 and long_token_count <= 1:
        level = QUALITY_MEDIUM
    else:
        level = QUALITY_LOW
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

    score = 100
    if text_chars < 300:
        score -= 40
    elif text_chars < 1000:
        score -= 15
    if long_token_count:
        score -= min(30, 10 * long_token_count)
    if noisy_page:
        score -= 20
    if weak_main_content:
        score -= 15
    if javascript_shell:
        score -= 35
    if not title and text_chars < 1000:
        score -= 5

    return {
        "level": level,
        "score": max(0, min(100, score)),
        "source": source,
        "reasons": reasons,
        "requiresBrowser": javascript_shell,
        "contentCompleteness": (
            content_signals.get("contentCompleteness", "unknown")
            if content_signals
            else ("low" if javascript_shell else "unknown")
        ),
        "signals": content_signals or {},
        "metrics": metrics,
        **stats,
    }


def score_json_content(
    serialized: str,
    *,
    truncated: bool = False,
    content_type: str = "",
) -> dict[str, Any]:
    """公开 JSON 接口输出的统一质量口径（解析成功即视为有效结构化正文）。"""
    chars = len(serialized)
    return {
        "level": QUALITY_HIGH if chars else QUALITY_LOW,
        "score": 100 if chars else 0,
        "source": "public_json",
        "reasons": [] if chars else ["empty_json_payload"],
        "jsonChars": chars,
        "truncated": truncated,
        "contentType": content_type,
    }


def _gate_evidence(quality: dict[str, Any]) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "level": quality.get("level"),
        "textChars": quality.get("textChars"),
    }
    if quality.get("reasons"):
        evidence["qualityReasons"] = list(quality["reasons"])
    signals = quality.get("signals")
    if isinstance(signals, dict) and signals.get("requiresBrowser"):
        evidence["signals"] = {
            key: signals[key]
            for key in ("dynamicDataShell", "shortApplicationShell", "loadingMarkerCount", "emptyLabeledValueCount")
            if key in signals
        }
    return evidence


def escalation_gate(data: dict[str, Any], *, ok: bool = True) -> tuple[str | None, dict[str, Any]]:
    """确定性升级裁决：返回 (升级理由码, 证据)；不升级返回 (None, {})。

    输入是 simple 路径结果（web_fetch / web_site_search）的 data。口径：
    - JS 壳信号（requiresBrowser）→ javascript_render_required（与既有行为一致，
      不区分 ok——simple 模式在编排层被硬性禁止升级）。
    - 站内搜索缺口理由 → 既有码透传。
    - 提取成功（ok=True）但 level=low 且带目标 URL → low_quality_extraction；
      失败结果（网络类）不带 quality 或不带 url，绝不升级（429/DNS/5xx 留在 A 路径）。
    """
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    if bool(data.get("requiresBrowser")) or bool(quality.get("requiresBrowser")):
        return ESCALATION_JAVASCRIPT_SHELL, _gate_evidence(quality)
    reason = str(quality.get("reason") or "")
    if reason in _SITE_SEARCH_ESCALATION_REASONS:
        return reason, {"reason": reason}
    if ok and data.get("url") and quality.get("level") == QUALITY_LOW:
        return ESCALATION_LOW_QUALITY, _gate_evidence(quality)
    return None, {}
