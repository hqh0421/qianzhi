"""Search 网络搜索节点处理器。

通过 agent 工具层复用 web_search + web_fetch：先搜索候选 URL，再按需读取网页正文。
"""

from __future__ import annotations

from typing import Any

from app.core.agent.tools.web_fetch import _web_fetch
from app.core.agent.tools.web_search import _web_search
from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template

MAX_SEARCH_NODE_FETCHES = 3
DEFAULT_FETCH_MAX_CHARS = 12000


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


class SearchNodeHandler(BaseNodeHandler):
    node_type = "search"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        raw_query = config.get("query", "")
        query = render_template(raw_query, context.user_input, context.step_outputs, context.variables) if raw_query else ""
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
            if fetch_pages and fetch_max_results > 0:
                for item in results[:fetch_max_results]:
                    url = str(item.get("url") or "").strip()
                    if not url:
                        continue
                    fetch_result = await _web_fetch(
                        {"url": url, "max_chars": fetch_max_chars},
                        context.session,
                    )
                    fetch_data = fetch_result.data or {}
                    fetched_pages.append(
                        {
                            "ok": fetch_result.ok,
                            "summary": fetch_result.summary,
                            "url": url,
                            "finalUrl": fetch_data.get("finalUrl") or url,
                            "title": fetch_data.get("title") or item.get("title") or "",
                            "text": fetch_data.get("text") or "",
                            "textChars": fetch_data.get("textChars", 0),
                            "truncated": bool(fetch_data.get("truncated")),
                            "errors": fetch_result.errors or [],
                        }
                    )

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
                    "results": results,
                    "fetchedPages": fetched_pages,
                    "quality": search_data.get("quality") or {},
                    "output": output,
                    "totalResults": search_data.get("totalResults", len(results)),
                },
            )
        except Exception as exc:
            error = f"搜索节点执行失败：{str(exc)[:200]}。请检查 SearXNG 服务或目标网页是否可访问。"
            return NodeExecutionResult(status="failed", output=error, error=error)

        error = "搜索节点未返回有效结果。"
        return NodeExecutionResult(status="failed", output=error, error=error)
