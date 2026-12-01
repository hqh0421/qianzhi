"""Knowledge 知识库检索节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template
from app.libs.logging import get_logger

logger = get_logger("nodes.knowledge")


class KnowledgeNodeHandler(BaseNodeHandler):
    node_type = "knowledge"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        kb_id = (config.get("knowledgeBaseId") or "").strip()
        if not kb_id:
            return NodeExecutionResult(status="failed", output=f"{context.node['title']}：未配置知识库 ID。", error="Missing knowledgeBaseId")

        raw_query = (config.get("query") or "").strip()
        query = render_template(raw_query, context.user_input, context.step_outputs, context.variables) if raw_query else ""
        if not query:
            query = context.user_input
        if not query or not query.strip():
            return NodeExecutionResult(status="failed", output=f"{context.node['title']}：查询文本为空。", error="Empty query")

        top_k = int(config.get("topK") or 5)
        score_threshold = float(config.get("scoreThreshold") or 0.0)
        retrieval_method = config.get("retrievalMethod") or "hybrid_search"

        logger.info(
            "Knowledge node executing: node=%s kb_id=%s query=%s top_k=%d method=%s config=%s",
            context.node.get("title", ""), kb_id, query[:100], top_k, retrieval_method, config,
        )

        try:
            from app.schemas.knowledge import RetrieveRequest
            from app.services.knowledge_service import KnowledgeService

            kb_service = KnowledgeService()
            req = RetrieveRequest(query=query, search_method=retrieval_method, top_k=top_k, score_threshold=score_threshold, score_threshold_enabled=score_threshold > 0)
            # 04/FR-2：以流程触发人身份做可见性过滤（自动化流程保守取 team + 本人 personal，
            # 不携带 Owner/Admin 视角）；不可见知识库按不存在失败，fail-closed。
            resp = await kb_service.retrieve(
                kb_id,
                context.workspace_id,
                req,
                actor_user_id=context.actor_user_id,
                actor_is_owner_admin=False,
            )

            logger.info(
                "Knowledge node retrieved: node=%s results=%d",
                context.node.get("title", ""), len(resp.results),
            )

            if not resp.results:
                output = f"{context.node['title']}：未检索到相关文档。"
            else:
                docs_text = "\n".join(f"[{i+1}] {r.content[:200]}{'...' if len(r.content) > 200 else ''}" for i, r in enumerate(resp.results))
                output = f"{context.node['title']}：检索到 {resp.total} 条相关文档：\n\n{docs_text}"

            return NodeExecutionResult(
                output=output, inputs={"query": query, "knowledgeBaseId": kb_id},
                outputs={"output": output, "documents": [{"content": r.content, "score": r.score, "document_id": r.document_id, "document_name": r.document_name} for r in resp.results], "count": resp.total},
            )
        except Exception as e:
            logger.exception("Knowledge node failed: node=%s error=%s", context.node.get("title", ""), str(e))
            return NodeExecutionResult(status="failed", output=f"{context.node['title']}：知识库检索失败：{str(e)}", error=str(e))
