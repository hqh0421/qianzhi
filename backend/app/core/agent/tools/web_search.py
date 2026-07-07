"""联网搜索工具 — 对齐 Sim search tool。

通过 SearXNG 实例聚合多个搜索引擎（百度、搜狗、Bing 等）进行网络搜索。
本地开发走 localhost:18888，Docker 环境走 searxng:8080，通过 settings.searxng_url 统一管理。
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import settings
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class WebSearchInput(BaseModel):
    query: str = Field(description="搜索查询关键词")
    engines: str | None = Field(default=None, description="搜索引擎（逗号分隔，如 baidu,sogou,bing），留空使用默认")
    lang: str = Field(default="zh", description="搜索语言：zh/en/auto")
    max_results: int = Field(default=10, description="返回结果数量")
    time_range: str | None = Field(default=None, description="时间范围：day/week/month/year，留空不限")


async def _web_search(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    query = str(payload.get("query") or "").strip()
    if not query:
        return AgentToolExecutionResult(ok=False, summary="搜索查询不能为空")

    engines = str(payload.get("engines") or "").strip()
    lang = str(payload.get("lang") or "zh").strip()
    max_results = int(payload.get("max_results") or 10)
    time_range = str(payload.get("time_range") or "").strip()

    searxng_url = settings.searxng_url.rstrip("/")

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
        results = all_results[:max_results]

        formatted = []
        for i, r in enumerate(results):
            formatted.append({
                "index": i + 1,
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "content": r.get("content", ""),
                "engine": r.get("engine", ""),
            })

        summary_text = f"搜索「{query}」返回 {len(results)} 条结果（共 {len(all_results)} 条）"
        if results:
            summary_text += "。" + "；".join(f"{r['title'][:30]}" for r in formatted[:3])

        return AgentToolExecutionResult(
            ok=True,
            summary=summary_text,
            data={
                "query": query,
                "results": formatted,
                "totalResults": len(all_results),
                "returnedResults": len(results),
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
