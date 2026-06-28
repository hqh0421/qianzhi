"""Search 网络搜索节点处理器。"""

from __future__ import annotations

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

        try:
            import httpx
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get("https://api.tavily.com/search", json={"query": query, "max_results": 5})
                if resp.status_code == 200:
                    data = resp.json()
                    results = data.get("results", [])
                    docs = "\n".join(f"[{i+1}] {r.get('title', '')}\n{r.get('content', '')[:200]}" for i, r in enumerate(results))
                    output = f"## {context.node['title']}\n\n搜索「{query}」返回 {len(results)} 条结果：\n\n{docs}" if docs else f"未找到「{query}」相关结果。"
                    return NodeExecutionResult(output=output, outputs={"results": data, "output": output})
        except Exception:
            pass

        return NodeExecutionResult(
            output=f"## {context.node['title']}\n\n搜索「{query}」完成（模拟）。",
            outputs={"results": None, "output": f"搜索「{query}」完成（模拟）。"},
        )
