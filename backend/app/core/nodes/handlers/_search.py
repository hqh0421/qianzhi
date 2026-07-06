"""Search 网络搜索节点处理器。

通过自建 SearXNG 实例聚合百度、搜狗、Bing 等搜索引擎进行网络搜索。
"""

from __future__ import annotations

from app.config import settings
from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template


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

        # SearXNG 实例地址：优先节点配置 > settings > 默认本地地址
        searxng_url = str(
            config.get("searxngUrl")
            or settings.searxng_url
            or "http://localhost:18888"
        ).rstrip("/")

        # 可选：指定搜索引擎（逗号分隔），为空则使用 SearXNG 默认引擎
        engines = str(config.get("engines") or "").strip()
        # 搜索语言，默认中文
        lang = str(config.get("lang") or "zh").strip()
        # 搜索条数
        max_results = int(config.get("maxResults") or 10)
        # 时间范围：空/day/month/year
        time_range = str(config.get("timeRange") or "").strip()

        try:
            import httpx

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
                if resp.status_code == 200:
                    data = resp.json()
                    all_results = data.get("results", [])
                    # 截取指定条数
                    results = all_results[:max_results]
                    docs = "\n".join(
                        f"[{i + 1}] [{r.get('title', '')}]({r.get('url', '')})\n{r.get('content', '')[:200]}"
                        for i, r in enumerate(results)
                    )
                    output = (
                        f"## {context.node['title']}\n\n"
                        f"搜索「{query}」返回 {len(results)} 条结果：\n\n{docs}"
                        if docs
                        else f"未找到「{query}」相关结果。"
                    )
                    return NodeExecutionResult(
                        output=output,
                        outputs={"results": results, "output": output, "totalResults": len(all_results)},
                    )
                error = f"SearXNG 搜索服务返回异常状态：HTTP {resp.status_code}"
                return NodeExecutionResult(status="failed", output=error, error=error)
        except Exception as exc:
            error = f"搜索请求失败：{str(exc)[:200]}。请检查 SearXNG 服务是否已启动。"
            return NodeExecutionResult(status="failed", output=error, error=error)

        error = "搜索节点未返回有效结果。"
        return NodeExecutionResult(status="failed", output=error, error=error)
