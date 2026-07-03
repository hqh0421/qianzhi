"""Search 网络搜索节点处理器。"""

from __future__ import annotations

import os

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

        api_key = str(config.get("apiKey") or os.getenv("TAVILY_API_KEY") or "").strip()
        if not api_key:
            error = "搜索节点未配置 TAVILY_API_KEY 或 apiKey，无法执行真实网络搜索。"
            return NodeExecutionResult(status="failed", output=error, error=error, inputs=context.inputs)

        try:
            import httpx
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"query": query, "max_results": int(config.get("maxResults") or 5)},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    results = data.get("results", [])
                    docs = "\n".join(f"[{i+1}] {r.get('title', '')}\n{r.get('content', '')[:200]}" for i, r in enumerate(results))
                    output = f"## {context.node['title']}\n\n搜索「{query}」返回 {len(results)} 条结果：\n\n{docs}" if docs else f"未找到「{query}」相关结果。"
                    return NodeExecutionResult(output=output, outputs={"results": data, "output": output})
                error = f"搜索服务返回异常状态：HTTP {resp.status_code}"
                return NodeExecutionResult(status="failed", output=error, error=error)
        except Exception as exc:
            error = f"搜索请求失败：{str(exc)[:200]}。请检查搜索服务配置或网络。"
            return NodeExecutionResult(status="failed", output=error, error=error)

        error = "搜索节点未返回有效结果。"
        return NodeExecutionResult(status="failed", output=error, error=error)
