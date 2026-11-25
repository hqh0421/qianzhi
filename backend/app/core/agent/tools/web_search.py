"""联网搜索工具 — 对齐 Sim search tool。

通过 SearXNG 实例聚合多个搜索引擎（百度、搜狗、Bing 等）进行网络搜索。
本地开发走 localhost:18888，Docker 环境走 searxng:8080，通过 settings.searxng_url 统一管理。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, Field

from app.config import settings
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.agent.tools.url_contract import dedupe_by_fingerprint


class WebSearchInput(BaseModel):
    query: str = Field(description="搜索查询关键词")
    engines: str | None = Field(default=None, description="搜索引擎（逗号分隔，如 baidu,sogou,bing），留空使用默认")
    lang: str = Field(default="zh", description="搜索语言：zh/en/auto")
    max_results: int | None = Field(default=None, description="返回结果数量；不填时由工具按查询意图自适应决定")
    recall_mode: str = Field(default="auto", alias="recallMode", description="召回模式：auto/focused/balanced/broad")
    time_range: str | None = Field(default=None, description="时间范围：day/week/month/year，留空不限")
    domains: list[str] = Field(
        default_factory=list,
        description="可选来源域名白名单，例如 [\"openai.com\", \"arxiv.org\"]",
    )
    searxng_url: str | None = Field(default=None, alias="searxngUrl", description="可选 SearXNG 地址，留空使用全局配置")


MIN_WEB_SEARCH_RESULTS = 5
DEFAULT_WEB_SEARCH_RESULTS = 10
MAX_WEB_SEARCH_RESULTS = 20
MAX_WEB_SEARCH_CANDIDATES = 30


_TRUSTED_NETLOCS = (
    "eastmoney.com",
    "10jqka.com.cn",
    "sina.com.cn",
    "sse.com.cn",
    "szse.cn",
    "cninfo.com.cn",
    "stcn.com",
    "cls.cn",
    "nbd.com.cn",
    "yicai.com",
    "cs.com.cn",
    "jrj.com.cn",
    "hexun.com",
    "xueqiu.com",
)

_TIME_SENSITIVE_INTENT = (
    "今天",
    "今日",
    "最新",
    "实时",
    "当前",
    "现在",
    "刚刚",
    "新闻",
    "股价",
    "行情",
    "价格",
    "政策",
    "版本",
    "发布",
)

_BROAD_RESEARCH_INTENT = (
    "调研",
    "主流",
    "对比",
    "比较",
    "方案",
    "趋势",
    "推荐",
    "选型",
    "竞品",
    "研究",
    "资料",
    "来源",
    "证据",
    "best practice",
    "compare",
    "comparison",
    "research",
    "trend",
)


def _tokenize_query(query: str) -> set[str]:
    text = query.lower()
    ascii_tokens = set(re.findall(r"[a-z0-9]{2,}", text))
    cjk_tokens = set(re.findall(r"[\u4e00-\u9fff]{2,}", text))
    compact_cjk = "".join(re.findall(r"[\u4e00-\u9fff]", text))
    grams = {compact_cjk[i : i + 2] for i in range(max(0, len(compact_cjk) - 1))}
    return {token for token in ascii_tokens | cjk_tokens | grams if token}


def _is_trusted_url(url: str) -> bool:
    host = urlparse(url or "").netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == domain or host.endswith(f".{domain}") for domain in _TRUSTED_NETLOCS)


def _normalize_domains(values: Any) -> set[str]:
    normalized: set[str] = set()
    for value in values or []:
        domain = str(value or "").strip().lower()
        if not domain:
            continue
        if "://" in domain:
            domain = urlparse(domain).netloc
        normalized.add(domain.removeprefix("www.").strip("/"))
    return {domain for domain in normalized if domain}


def _matches_domains(url: str, domains: set[str]) -> bool:
    if not domains:
        return True
    host = urlparse(url or "").netloc.lower().removeprefix("www.")
    return any(host == domain or host.endswith(f".{domain}") for domain in domains)


def _is_time_sensitive_query(query: str) -> bool:
    lowered = query.lower()
    has_recent_keyword = any(keyword in lowered for keyword in _TIME_SENSITIVE_INTENT)
    has_year_pattern = bool(re.search(r"20\d{2}[-年/]\d{1,2}", query))
    return has_recent_keyword or has_year_pattern


def _is_broad_research_query(query: str) -> bool:
    lowered = query.lower()
    return any(keyword in lowered for keyword in _BROAD_RESEARCH_INTENT)


def _coerce_optional_int(value: Any) -> int | None:
    if value in (None, "", "auto"):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _resolve_recall_plan(query: str, raw_max_results: Any = None, raw_mode: Any = "auto") -> dict[str, Any]:
    explicit_max = _coerce_optional_int(raw_max_results)
    mode = str(raw_mode or "auto").strip().lower()
    if mode not in {"auto", "focused", "balanced", "broad"}:
        mode = "auto"

    if explicit_max is not None:
        max_results = max(1, min(MAX_WEB_SEARCH_RESULTS, explicit_max))
        candidate_count = min(MAX_WEB_SEARCH_CANDIDATES, max(max_results * 3, max_results, DEFAULT_WEB_SEARCH_RESULTS))
        return {
            "mode": mode,
            "reason": "explicit_max_results",
            "explicitMaxResults": True,
            "maxResults": max_results,
            "candidateCount": candidate_count,
        }

    time_sensitive = _is_time_sensitive_query(query)
    broad_research = _is_broad_research_query(query)

    if mode == "focused":
        max_results = 6
        reason = "focused_mode"
    elif mode == "broad":
        max_results = 15
        reason = "broad_mode"
    elif mode == "balanced":
        max_results = DEFAULT_WEB_SEARCH_RESULTS
        reason = "balanced_mode"
    elif time_sensitive:
        max_results = 12
        reason = "time_sensitive_auto"
    elif broad_research:
        max_results = 15
        reason = "broad_research_auto"
    else:
        max_results = DEFAULT_WEB_SEARCH_RESULTS
        reason = "default_auto"

    max_results = max(MIN_WEB_SEARCH_RESULTS, min(MAX_WEB_SEARCH_RESULTS, max_results))
    candidate_count = min(MAX_WEB_SEARCH_CANDIDATES, max(max_results * 2, 20))
    return {
        "mode": mode,
        "reason": reason,
        "explicitMaxResults": False,
        "maxResults": max_results,
        "candidateCount": candidate_count,
    }


def _domain_key(url: str) -> str:
    host = urlparse(url or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _result_relevance_score(query: str, item: dict[str, Any]) -> float:
    query_tokens = _tokenize_query(query)
    if not query_tokens:
        return 0.0
    haystack = f"{item.get('title') or ''} {item.get('content') or ''}".lower()
    matched = sum(1 for token in query_tokens if token in haystack)
    return matched / max(1, len(query_tokens))


def _rank_search_results(query: str, results: list[dict[str, Any]], *, time_sensitive: bool) -> list[dict[str, Any]]:
    def rank_key(item: dict[str, Any]) -> tuple[float, float, int, int]:
        recency = item.get("recency") if isinstance(item.get("recency"), dict) else {}
        recency_score = float(recency.get("score") or 0)
        relevance_score = _result_relevance_score(query, item)
        trusted = 1 if _is_trusted_url(str(item.get("url") or "")) else 0
        original_index = int(item.get("originalIndex") or 999)
        if time_sensitive:
            return (recency_score, relevance_score, trusted, -original_index)
        return (relevance_score, float(trusted), recency_score, -original_index)

    return sorted(results, key=rank_key, reverse=True)


def _diversify_results(results: list[dict[str, Any]], target_count: int) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    domain_counts: dict[str, int] = {}
    for item in results:
        domain = _domain_key(str(item.get("url") or ""))
        count = domain_counts.get(domain, 0)
        if domain and count >= 2:
            deferred.append(item)
            continue
        selected.append(item)
        if domain:
            domain_counts[domain] = count + 1
        if len(selected) >= target_count:
            break

    if len(selected) < target_count:
        selected.extend(deferred[: target_count - len(selected)])
    for i, item in enumerate(selected, start=1):
        item["index"] = i
    return selected


def _date_variants(now: datetime) -> set[str]:
    return {
        now.strftime("%Y-%m-%d"),
        now.strftime("%Y/%m/%d"),
        f"{now.year}年{now.month}月{now.day}日",
        f"{now.month}月{now.day}日",
        f"{now.month:02d}月{now.day:02d}日",
    }


def _recency_score(text: str, now: datetime) -> tuple[float, list[str]]:
    reasons: list[str] = []
    normalized = text.lower()
    if any(value in text for value in _date_variants(now)):
        return 1.0, ["current_date_match"]
    if any(token in normalized for token in ("刚刚", "分钟前", "小时前", "today", "minutes ago", "hours ago")):
        return 0.95, ["relative_recent"]
    if "昨天" in normalized or "昨日" in normalized or (now - timedelta(days=1)).strftime("%Y-%m-%d") in normalized:
        return 0.75, ["yesterday_match"]

    dated_scores: list[float] = []
    for year, month, day in re.findall(r"(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})", text):
        try:
            dt = datetime(int(year), int(month), int(day), tzinfo=now.tzinfo)
        except ValueError:
            continue
        days_old = max(0, (now.date() - dt.date()).days)
        if days_old <= 1:
            dated_scores.append(0.8)
        elif days_old <= 7:
            dated_scores.append(0.55)
        elif days_old <= 31:
            dated_scores.append(0.35)
        else:
            dated_scores.append(0.1)
    for month, day in re.findall(r"(?<!年)(\d{1,2})月(\d{1,2})日", text):
        try:
            dt = datetime(now.year, int(month), int(day), tzinfo=now.tzinfo)
        except ValueError:
            continue
        days_old = max(0, (now.date() - dt.date()).days)
        if days_old <= 1:
            dated_scores.append(0.8)
        elif days_old <= 7:
            dated_scores.append(0.55)
        elif days_old <= 31:
            dated_scores.append(0.35)
        else:
            dated_scores.append(0.1)
    if dated_scores:
        score = max(dated_scores)
        reasons.append("dated_content")
        if score <= 0.35:
            reasons.append("stale_date")
        return score, reasons
    return 0.4, ["no_date_signal"]


def _score_search_quality(query: str, results: list[dict[str, Any]], now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(ZoneInfo(settings.app_timezone))
    query_tokens = _tokenize_query(query)
    time_sensitive = _is_time_sensitive_query(query)
    if not results:
        return {
            "score": 0.0,
            "level": "empty",
            "relevantResults": 0,
            "trustedResults": 0,
            "recentResults": 0,
            "timeSensitive": time_sensitive,
            "reasons": ["no_results"],
        }

    relevant = 0
    trusted = 0
    recent = 0
    stale = 0
    engines: set[str] = set()
    for item in results:
        title = str(item.get("title") or "")
        content = str(item.get("content") or "")
        url = str(item.get("url") or "")
        haystack = f"{title} {content}".lower()
        if query_tokens and any(token in haystack for token in query_tokens):
            relevant += 1
        if _is_trusted_url(url):
            trusted += 1
        engine = str(item.get("engine") or "").strip()
        if engine:
            engines.add(engine)
        recency = item.get("recency") if isinstance(item.get("recency"), dict) else {}
        recency_value = float(recency.get("score") or 0)
        if recency_value >= 0.7:
            recent += 1
        if "stale_date" in (recency.get("reasons") or []):
            stale += 1

    result_ratio = min(len(results), 5) / 5
    relevant_ratio = relevant / max(1, len(results))
    trusted_ratio = trusted / max(1, len(results))
    diversity_ratio = min(len(engines), 3) / 3
    recent_ratio = recent / max(1, len(results))
    if time_sensitive:
        score = round(
            (0.15 * result_ratio)
            + (0.25 * relevant_ratio)
            + (0.2 * trusted_ratio)
            + (0.1 * diversity_ratio)
            + (0.3 * recent_ratio),
            2,
        )
    else:
        score = round(
            (0.3 * result_ratio)
            + (0.3 * relevant_ratio)
            + (0.2 * trusted_ratio)
            + (0.1 * diversity_ratio)
            + (0.1 * recent_ratio),
            2,
        )

    if score >= 0.7:
        level = "high"
    elif score >= 0.45:
        level = "medium"
    else:
        level = "low"

    reasons: list[str] = []
    if relevant == 0:
        reasons.append("low_query_overlap")
    if trusted == 0:
        reasons.append("no_trusted_sources")
    if len(results) < 3:
        reasons.append("few_results")
    if time_sensitive and recent == 0:
        reasons.append("no_recent_sources")
    if stale:
        reasons.append("contains_stale_sources")

    return {
        "score": score,
        "level": level,
        "relevantResults": relevant,
        "trustedResults": trusted,
        "recentResults": recent,
        "staleResults": stale,
        "engineCount": len(engines),
        "timeSensitive": time_sensitive,
        "reasons": reasons,
    }


def _normalize_unresponsive_engines(value: Any) -> list[dict[str, str]]:
    """Normalize SearXNG's ``unresponsive_engines`` response field."""
    if not isinstance(value, list):
        return []

    normalized: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in value:
        name = ""
        reason = ""
        if isinstance(item, (list, tuple)):
            if item:
                name = str(item[0] or "").strip()
            if len(item) > 1:
                reason = str(item[1] or "").strip()
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("engine") or "").strip()
            reason = str(item.get("reason") or item.get("error") or "").strip()

        if not name:
            continue
        key = (name, reason)
        if key in seen:
            continue
        seen.add(key)
        normalized.append({"engine": name, "reason": reason or "unknown error"})
    return normalized


def _unresponsive_engine_summary(engines: list[dict[str, str]], *, limit: int = 5) -> str:
    visible = engines[:limit]
    summary = "、".join(f"{item['engine']}（{item['reason']}）" for item in visible)
    if len(engines) > limit:
        summary += f"等 {len(engines)} 个引擎"
    return summary


async def _web_search(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    query = str(payload.get("query") or "").strip()
    if not query:
        return AgentToolExecutionResult(ok=False, summary="搜索查询不能为空")

    engines = str(payload.get("engines") or "").strip()
    lang = str(payload.get("lang") or "zh").strip()
    recall_plan = _resolve_recall_plan(
        query,
        payload.get("max_results", payload.get("maxResults")),
        payload.get("recall_mode", payload.get("recallMode", "auto")),
    )
    max_results = int(recall_plan["maxResults"])
    candidate_count = int(recall_plan["candidateCount"])
    time_range = str(payload.get("time_range") or "").strip()
    requested_domains = _normalize_domains(payload.get("domains"))

    searxng_url = str(payload.get("searxng_url") or payload.get("searxngUrl") or settings.searxng_url).rstrip("/")

    try:
        params: dict = {
            "q": query,
            "format": "json",
            "language": lang,
        }
        if engines:
            params["engines"] = engines
        if time_range:
            params["time_range"] = time_range

        async with httpx.AsyncClient(
            timeout=15,
            transport=httpx.AsyncHTTPTransport(proxy=None),
        ) as client:
            resp = await client.get(f"{searxng_url}/search", params=params)

        if resp.status_code != 200:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"SearXNG 返回 HTTP {resp.status_code}",
            )

        data = resp.json()
        all_results = data.get("results", [])
        unresponsive_engines = _normalize_unresponsive_engines(data.get("unresponsive_engines"))
        if not all_results and unresponsive_engines:
            summary = (
                "SearXNG 未返回搜索结果，且搜索引擎连接失败："
                f"{_unresponsive_engine_summary(unresponsive_engines)}"
            )
            return AgentToolExecutionResult(
                ok=False,
                summary=summary,
                data={
                    "query": query,
                    "results": [],
                    "totalResults": 0,
                    "returnedResults": 0,
                    "unresponsiveEngines": unresponsive_engines,
                },
                errors=[summary],
            )
        candidate_results = [
            result for result in all_results if _matches_domains(str(result.get("url") or ""), requested_domains)
        ][:candidate_count]
        # 模块 10 W2：URL 契约——规范化 + 指纹去重
        # （同文不同 tracking 变体折叠为同一指纹），剔除量进 summary
        candidate_results, dedupe_removed = dedupe_by_fingerprint([dict(r) for r in candidate_results])

        formatted = []
        now = datetime.now(ZoneInfo(settings.app_timezone))
        for i, r in enumerate(candidate_results):
            title = r.get("title", "")
            content = r.get("content", "")
            recency_score, recency_reasons = _recency_score(
                f"{title} {content}",
                now,
            )
            formatted.append({
                "index": i + 1,
                "originalIndex": i + 1,
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "urlFingerprint": r.get("urlFingerprint", ""),
                "content": r.get("content", ""),
                "engine": r.get("engine", ""),
                "recency": {
                    "score": recency_score,
                    "reasons": recency_reasons,
                },
            })

        time_sensitive = _is_time_sensitive_query(query)
        ranked = _rank_search_results(query, formatted, time_sensitive=time_sensitive)
        formatted = _diversify_results(ranked, max_results)

        quality = _score_search_quality(query, formatted)
        dedupe_note = f"，URL 去重剔除 {dedupe_removed} 条" if dedupe_removed else ""
        summary_text = (
            f"搜索「{query}」返回 {len(formatted)} 条结果"
            f"（候选 {len(candidate_results)} / 共 {len(all_results)} 条，召回 {recall_plan['reason']}{dedupe_note}）"
        )
        if formatted:
            summary_text += "。" + "；".join(f"{r['title'][:30]}" for r in formatted[:3])
        summary_text += f"。质量评分 {quality['score']}（{quality['level']}）"
        if quality.get("timeSensitive"):
            summary_text += f"，近期结果 {quality.get('recentResults', 0)} 条"
        if quality["level"] in {"empty", "low"}:
            summary_text += "，建议换更精确关键词或基于已有结果谨慎回答"
        if unresponsive_engines:
            summary_text += f"；另有 {len(unresponsive_engines)} 个搜索引擎不可用"

        return AgentToolExecutionResult(
            ok=True,
            summary=summary_text,
            data={
                "query": query,
                "results": formatted,
                "totalResults": len(all_results),
                "candidateResults": len(candidate_results),
                "returnedResults": len(formatted),
                "recall": recall_plan,
                "quality": quality,
                "unresponsiveEngines": unresponsive_engines,
                "domainFilter": sorted(requested_domains),
            },
        )
    except Exception as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"搜索失败：{str(exc)[:200]}",
        )


def register_web_search_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="web_search",
            title="联网搜索",
            description="搜索互联网获取实时信息。通过 SearXNG 聚合百度、搜狗、Bing 等搜索引擎，返回标题、URL 和摘要。",
            category="search",
            input_model=WebSearchInput,
            executor=_web_search,
            defer_loading=False,
        )
    )
