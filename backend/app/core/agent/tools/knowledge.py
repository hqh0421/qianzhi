"""知识库检索工具 — 对齐 Sim knowledge_search tool。

注册到 agent tool registry，节点和 copilot 子智能体都能调用。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.tools.knowledge")


class KnowledgeSearchInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    graph_enabled: bool = Field(default=True, alias="graphEnabled")
    graph_hops: int = Field(default=1, alias="graphHops", ge=1, le=2)
    graph_conflict_policy: str = Field(default="all", alias="graphConflictPolicy")
    graph_max_nodes: int = Field(default=50, alias="graphMaxNodes", ge=2, le=500)
    graph_max_results: int = Field(default=20, alias="graphMaxResults", ge=1, le=100)
    graph_timeout_ms: int = Field(default=1500, alias="graphTimeoutMs", ge=50, le=30000)
    graph_context_max_tokens: int = Field(default=2000, alias="graphContextMaxTokens", ge=128, le=32000)
    knowledge_base_id: str = Field(..., alias="knowledgeBaseId", description="知识库 ID")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    query: str = Field(..., description="搜索查询文本")
    top_k: int = Field(default=5, alias="topK", ge=1, le=20, description="返回结果数量")
    search_method: str = Field(
        default="hybrid_search",
        alias="searchMethod",
        description="检索方法：semantic_search / full_text_search / hybrid_search / keyword_search",
    )
    score_threshold: float = Field(
        default=0.0,
        alias="scoreThreshold",
        ge=0.0,
        le=1.0,
        description="分数阈值，低于此分数的结果会被过滤",
    )


async def _knowledge_search(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """执行知识库检索。"""
    kb_id = payload.get("knowledge_base_id", "").strip()
    query = payload.get("query", "").strip()

    if not kb_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 knowledge_base_id 参数")
    if not query:
        return AgentToolExecutionResult(ok=False, summary="缺少 query 参数")
    workspace_id = str(payload.get("workspace_id") or "").strip()
    if not workspace_id:
        return AgentToolExecutionResult(ok=False, summary="知识库检索缺少工作区上下文", errors=["missing workspaceId"])

    top_k = payload.get("top_k", 5)
    search_method = payload.get("search_method", "hybrid_search")
    score_threshold = payload.get("score_threshold", 0.0)
    graph_enabled = payload.get("graph_enabled", payload.get("graphEnabled", True))
    graph_hops = payload.get("graph_hops", payload.get("graphHops", 1))
    graph_conflict_policy = payload.get("graph_conflict_policy", payload.get("graphConflictPolicy", "all"))
    graph_max_nodes = payload.get("graph_max_nodes", payload.get("graphMaxNodes", 50))
    graph_max_results = payload.get(
        "graph_max_results", payload.get("graphMaxResults", 20)
    )
    graph_timeout_ms = payload.get("graph_timeout_ms", payload.get("graphTimeoutMs", 1500))
    graph_context_max_tokens = payload.get("graph_context_max_tokens", payload.get("graphContextMaxTokens", 2000))

    try:
        from app.schemas.knowledge import RetrieveRequest
        from app.services.knowledge_service import KnowledgeService

        kb_service = KnowledgeService()
        req = RetrieveRequest(
            query=query,
            search_method=search_method,
            top_k=top_k,
            score_threshold=score_threshold,
            score_threshold_enabled=score_threshold > 0,
            graph_enabled=graph_enabled,
            graph_hops=graph_hops,
            graph_conflict_policy=graph_conflict_policy,
            graph_max_nodes=graph_max_nodes,
            graph_max_results=graph_max_results,
            graph_timeout_ms=graph_timeout_ms,
            graph_context_max_tokens=graph_context_max_tokens,
        )
        from app.api.v1.identity import current_actor_context

        # 04/FR-2：以当前操作者身份做可见性过滤——不可见知识库按不存在处理（fail-closed）。
        actor = current_actor_context()
        resp = await kb_service.retrieve(
            kb_id,
            workspace_id,
            req,
            actor_user_id=actor.user_id if actor else None,
            actor_is_owner_admin=(actor.role in {"owner", "admin"}) if actor else False,
        )

        # 引用归属可回溯（04/FR-2）：每条结果标注来源知识库。
        results = [
            {
                "content": r.content,
                "score": r.score,
                "document_id": r.document_id,
                "document_name": r.document_name,
                "knowledge_base_id": kb_id,
                "metadata": r.metadata,
            }
            for r in resp.results
        ]

        summary = f"检索到 {resp.total} 条相关文档" if results else "未检索到相关文档"
        return AgentToolExecutionResult(
            ok=True,
            summary=summary,
            data={
                "query": resp.query,
                "results": results,
                "total": resp.total,
                "retrievalRoute": resp.retrieval_route,
                "routeConfidence": resp.route_confidence,
                "routeReasons": resp.route_reasons,
                "graphResults": resp.graph_results,
                "context": resp.context,
                "citations": resp.citations,
                "graphTimedOut": resp.graph_timed_out,
                "graphLatencyMs": resp.graph_latency_ms,
                "contextTruncated": resp.context_truncated,
                "contextTokenEstimate": resp.context_token_estimate,
                "contextBudgetTokens": resp.context_budget_tokens,
            },
        )
    except Exception as e:
        logger.error("Knowledge search failed: %s", str(e)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"知识库检索失败：{str(e)[:200]}")


class ListKnowledgeBasesInput(BaseModel):
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    page: int = Field(default=1, ge=1, description="页码")
    page_size: int = Field(default=20, alias="pageSize", ge=1, le=100, description="每页数量")


async def _list_knowledge_bases(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """列出当前用户可见的知识库（04/FR-1：team 全部 + 自己的 personal）。"""
    try:
        from app.api.v1.identity import current_actor_context
        from app.services.knowledge_service import KnowledgeService

        kb_service = KnowledgeService()
        page = payload.get("page", 1)
        page_size = payload.get("page_size", 20)
        workspace_id = str(payload.get("workspace_id") or "").strip()
        if not workspace_id:
            return AgentToolExecutionResult(
                ok=False,
                summary="知识库列表缺少工作区上下文",
                errors=["missing workspaceId"],
            )
        actor = current_actor_context()
        items, total = await kb_service.list_kbs(
            workspace_id,
            page,
            page_size,
            actor_user_id=actor.user_id if actor else None,
            actor_is_owner_admin=(actor.role in {"owner", "admin"}) if actor else False,
        )

        kb_list = [
            {
                "id": item["kb"].id,
                "name": item["kb"].name,
                "description": item["kb"].description,
                "document_count": item["document_count"],
            }
            for item in items
        ]

        summary = f"找到 {total} 个知识库" if kb_list else "没有可用的知识库"
        return AgentToolExecutionResult(
            ok=True,
            summary=summary,
            data={"knowledge_bases": kb_list, "total": total},
        )
    except Exception as e:
        logger.error("List knowledge bases failed: %s", str(e)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"获取知识库列表失败：{str(e)[:200]}")


def register_knowledge_tools(registry) -> None:
    """注册知识库工具到 Agent 工具注册表。"""
    registry.register(
        AgentToolDefinition(
            name="knowledge_search",
            title="知识库检索",
            description="从指定知识库中检索与查询文本相关的文档片段。支持语义检索、全文检索、混合检索和关键词检索。",
            category="knowledge",
            input_model=KnowledgeSearchInput,
            executor=_knowledge_search,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="list_knowledge_bases",
            title="列出知识库",
            description="获取所有可用知识库的列表，包含 ID、名称、描述和文档数量。在搜索知识库前应先调用此工具了解有哪些知识库可用。",
            category="knowledge",
            input_model=ListKnowledgeBasesInput,
            executor=_list_knowledge_bases,
        )
    )
