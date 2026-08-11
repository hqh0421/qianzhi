"""Search 网络搜索节点处理器。

通过 agent 工具层复用 web_search + web_fetch：先搜索候选 URL，再按需读取网页正文。
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.agent.tools.web_fetch import _web_fetch
from app.core.agent.tools.web_retrieval import _web_retrieve
from app.core.agent.tools.web_search import _web_search
from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template

MAX_SEARCH_NODE_FETCHES = 3
MAX_SEARCH_NODE_CONCURRENCY = 3
DEFAULT_FETCH_MAX_CHARS = 12000
FETCH_MODES = {"search_only", "static", "enhanced"}


def _coerce_bool(value: Any, fallback: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "y", "on"}:
            return True
        if lowered in {"0", "false", "no", "n", "off"}:
            return False
    if value is None:
        return fallback
    return bool(value)


def _coerce_int(value: Any, fallback: int, *, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = fallback
    return max(minimum, min(maximum, parsed))


def _coerce_optional_int(value: Any, *, minimum: int, maximum: int) -> int | None:
    if value in (None, "", "auto"):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return max(minimum, min(maximum, parsed))


def _fetch_status(*, ok: bool, data: dict[str, Any], errors: list[str]) -> str:
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    if data.get("requiresBrowser") or quality.get("requiresBrowser"):
        return "dynamic_required"
    if ok and data.get("truncated"):
        return "partial"
    if ok and (data.get("text") or data.get("json")):
        return "success"
    status_code = data.get("statusCode")
    if status_code in {401, 403}:
        return "access_denied"
    if status_code == 429:
        return "rate_limited"
    message = " ".join(errors).lower()
    if "timeout" in message or "超时" in message:
        return "timeout"
    return "failed"


def _page_from_fetch(
    item: dict[str, Any],
    *,
    index: int,
    ok: bool,
    summary: str,
    data: dict[str, Any],
    errors: list[str],
    route: dict[str, Any] | None = None,
) -> dict[str, Any]:
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    return {
        "searchIndex": index,
        "ok": ok,
        "status": _fetch_status(ok=ok, data=data, errors=errors),
        "summary": summary,
        "url": str(item.get("url") or ""),
        "finalUrl": data.get("finalUrl") or item.get("url") or "",
        "title": data.get("title") or item.get("title") or "",
        "text": data.get("text") or "",
        "mainText": data.get("mainText") or "",
        "fallbackText": data.get("fallbackText") or "",
        "markdown": data.get("markdown") or "",
        "metadata": data.get("metadata") or {},
        "sections": data.get("sections") or [],
        "extractionMethod": data.get("extractionMethod") or "",
        "quality": quality,
        "requiresBrowser": bool(data.get("requiresBrowser") or quality.get("requiresBrowser")),
        "textChars": data.get("textChars", 0),
        "totalChars": data.get("totalChars", data.get("rawTextChars", 0)),
        "returnedChars": data.get("returnedChars", data.get("textChars", 0)),
        "truncated": bool(data.get("truncated")),
        "nextCursor": data.get("nextCursor"),
        "route": route or {},
        "errors": errors,
    }


async def _fetch_static_page(
    item: dict[str, Any],
    *,
    index: int,
    max_chars: int,
    session: Any,
    semaphore: asyncio.Semaphore,
) -> dict[str, Any]:
    url = str(item.get("url") or "").strip()
    if not url:
        return _page_from_fetch(
            item,
            index=index,
            ok=False,
            summary="搜索结果缺少 URL",
            data={},
            errors=["Missing result URL"],
        )
    async with semaphore:
        result = await _web_fetch({"url": url, "max_chars": max_chars}, session)
    return _page_from_fetch(
        item,
        index=index,
        ok=result.ok,
        summary=result.summary,
        data=result.data or {},
        errors=result.errors or [],
    )


async def _enhance_page(
    page: dict[str, Any],
    item: dict[str, Any],
    *,
    max_chars: int,
    session: Any,
) -> dict[str, Any]:
    result = await _web_retrieve(
        {
            "url": item.get("url"),
            "intent": "read",
            "mode": "auto",
            "max_chars": max_chars,
            "timeout_seconds": 60,
            "allow_ai_fallback": False,
        },
        session,
    )
    wrapped = result.data or {}
    result_data = wrapped.get("result") if isinstance(wrapped.get("result"), dict) else {}
    enhanced = _page_from_fetch(
        item,
        index=int(page.get("searchIndex") or 0),
        ok=result.ok,
        summary=result.summary,
        data=result_data,
        errors=result.errors or [],
        route=wrapped.get("route") if isinstance(wrapped.get("route"), dict) else {},
    )
    enhanced["enhanced"] = True
    enhanced["toolCalls"] = wrapped.get("toolCalls") or []
    return enhanced


class SearchNodeHandler(BaseNodeHandler):
    node_type = "search"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        raw_query = config.get("query", "")
        query = (
            render_template(raw_query, context.user_input, context.step_outputs, context.variables)
            if raw_query
            else ""
        )
        if not query:
            query = context.user_input
        if not query or not query.strip():
            return NodeExecutionResult(status="failed", output="搜索查询为空。", error="Missing query")

        # 可选：指定搜索引擎（逗号分隔），为空则使用 SearXNG 默认引擎
        engines = str(config.get("engines") or "").strip()
        # 搜索语言，默认中文
        lang = str(config.get("lang") or "zh").strip()
        # 搜索条数：留空/auto 时由 web_search 根据查询意图动态决定
        max_results = _coerce_optional_int(config.get("maxResults"), minimum=1, maximum=20)
        recall_mode = str(config.get("recallMode") or "auto").strip() or "auto"
        # 时间范围：空/day/month/year
        time_range = str(config.get("timeRange") or "").strip()
        fetch_pages = _coerce_bool(config.get("fetchPages"), True)
        configured_mode = str(config.get("fetchMode") or "").strip()
        fetch_mode = configured_mode if configured_mode in FETCH_MODES else ("static" if fetch_pages else "search_only")
        fetch_max_results = _coerce_int(
            config.get("fetchMaxResults"),
            3,
            minimum=0,
            maximum=MAX_SEARCH_NODE_FETCHES,
        )
        fetch_max_chars = _coerce_int(
            config.get("fetchMaxChars"),
            DEFAULT_FETCH_MAX_CHARS,
            minimum=1000,
            maximum=30000,
        )
        dynamic_max_results = _coerce_int(config.get("dynamicMaxResults"), 1, minimum=0, maximum=3)

        try:
            search_payload: dict[str, Any] = {
                "query": query,
                "lang": lang,
                "recallMode": recall_mode,
            }
            if max_results is not None:
                search_payload["max_results"] = max_results
            if engines:
                search_payload["engines"] = engines
            if time_range:
                search_payload["time_range"] = time_range
            searxng_url = str(config.get("searxngUrl") or "").strip()
            if searxng_url:
                search_payload["searxngUrl"] = searxng_url

            search_result = await _web_search(search_payload, context.session)
            if not search_result.ok:
                error = search_result.summary
                return NodeExecutionResult(status="failed", output=error, error=error)

            search_data = search_result.data or {}
            results = list(search_data.get("results") or [])
            fetched_pages: list[dict[str, Any]] = []
            if fetch_mode != "search_only" and fetch_max_results > 0:
                selected_results = results[:fetch_max_results]
                semaphore = asyncio.Semaphore(MAX_SEARCH_NODE_CONCURRENCY)
                fetched_pages = await asyncio.gather(
                    *(
                        _fetch_static_page(
                            item,
                            index=index,
                            max_chars=fetch_max_chars,
                            session=context.session,
                            semaphore=semaphore,
                        )
                        for index, item in enumerate(selected_results)
                    )
                )
                if fetch_mode == "enhanced" and dynamic_max_results > 0:
                    enhanced_count = 0
                    for index, page in enumerate(fetched_pages):
                        if page.get("status") != "dynamic_required" or enhanced_count >= dynamic_max_results:
                            continue
                        fetched_pages[index] = await _enhance_page(
                            page,
                            selected_results[index],
                            max_chars=fetch_max_chars,
                            session=context.session,
                        )
                        enhanced_count += 1

            enriched_results: list[dict[str, Any]] = []
            fetched_by_index = {int(page["searchIndex"]): page for page in fetched_pages}
            for index, item in enumerate(results):
                enriched = dict(item)
                if index in fetched_by_index:
                    enriched["fetch"] = fetched_by_index[index]
                enriched_results.append(enriched)

            docs = "\n".join(
                f"[{i + 1}] [{r.get('title', '')}]({r.get('url', '')})\n{r.get('content', '')[:200]}"
                for i, r in enumerate(results)
            )
            fetched_docs = "\n\n".join(
                f"### 正文 {i + 1}: {page.get('title') or page.get('finalUrl')}\n"
                f"URL: {page.get('finalUrl')}\n"
                f"{str(page.get('text') or '')[:1200]}"
                for i, page in enumerate(fetched_pages)
                if page.get("ok") and page.get("text")
            )
            if docs:
                output = f"## {context.node['title']}\n\n搜索「{query}」返回 {len(results)} 条结果：\n\n{docs}"
                if fetched_docs:
                    output += f"\n\n## 已读取网页正文\n\n{fetched_docs}"
            else:
                output = f"未找到「{query}」相关结果。"

            return NodeExecutionResult(
                output=output,
                outputs={
                    "results": enriched_results,
                    "fetchedPages": fetched_pages,
                    "quality": search_data.get("quality") or {},
                    "fetchMode": fetch_mode,
                    "output": output,
                    "totalResults": search_data.get("totalResults", len(results)),
                },
            )
        except Exception as exc:
            error = f"搜索节点执行失败：{str(exc)[:200]}。请检查 SearXNG 服务或目标网页是否可访问。"
            return NodeExecutionResult(status="failed", output=error, error=error)

        error = "搜索节点未返回有效结果。"
        return NodeExecutionResult(status="failed", output=error, error=error)
