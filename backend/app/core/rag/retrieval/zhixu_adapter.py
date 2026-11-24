"""知序检索适配器（替换内置 RAG 的检索腿，不碰解析/摄入/生成）。

设计边界：
- 只实现与 RetrievalService.retrieve 相同的接口 `retrieve(query, config) -> list[Document]`；
- 知序是"只给证据、不做生成"的可信记忆层，因此本适配器只把命中翻译成千智已有 Document，
  Agent 侧的 citations 组装、图谱增强、响应封装全部沿用原链路；
- 租户由知序 Key 决定，workspace_id **不进请求体**；workspace_id 只用于选哪把 Key；
- principal.labels 只在有真实调用者时下发；无上下文时省略 principal，让知序走保守模式
  （只放行无 acl 的存量文档），绝不因为拿不到身份就放宽成全租户。

灰度顺序红线：先全量传 principal → 再给文档打 meta.acl。反序会让受限文档谁都看不到。
"""

from __future__ import annotations

from typing import Any

import httpx

from app.api.v1.identity import current_actor_context
from app.config import Settings, settings
from app.core.rag.entities.document import Document
from app.core.rag.entities.retrieval_config import RetrievalConfig


class ZhiXuRetrievalError(RuntimeError):
    """知序通道不可用或返回业务错误；不静默伪造空结果。"""


def principal_labels() -> list[str]:
    """把千智上下文映射为知序标签集合（逐字一致，不做大小写归一之外的变形）。"""
    actor = current_actor_context()
    if not actor or not actor.user_id:
        return []
    labels = [f"owner:{actor.user_id.lower()}"]
    if actor.role:
        labels.append(f"role:{actor.role.lower()}")
    return labels


class ZhiXuRetrievalAdapter:
    """POST /v1/knowledge/query → list[Document]，字段映射对齐千智现有 citation 链。"""

    def __init__(self, *, workspace_id: str, kb_id: str, cfg: Settings = settings):
        self.workspace_id = workspace_id
        self.kb_id = kb_id
        self.cfg = cfg

    def _tenant_id(self) -> str:
        return f"qz_{self.workspace_id}"

    def _api_key(self) -> str:
        # Key 映射优先用 qz_<workspace_id>，兼容直接以 workspace_id 登记的存量配置。
        for tenant_id in (self._tenant_id(), self.workspace_id):
            for entry in self.cfg.zhixu_tenant_key_map.split(","):
                key, _, value = entry.partition(":")
                if key.strip() == tenant_id and value.strip():
                    return value.strip()
        return self.cfg.zhixu_api_key

    def _document(self, item: dict[str, Any]) -> Document:
        anchor = item.get("anchor") or {}
        chunk_id = str(item.get("chunk_id") or "")
        pages = list(item.get("pages") or [])
        paragraphs = list(item.get("paragraphs") or [])
        title = str(item.get("title") or anchor.get("filename") or "")
        document_id = str(anchor.get("object_key") or item.get("episode_id") or chunk_id)
        metadata = {
            "score": float(item.get("score") or 0.0),
            "vector_id": chunk_id,
            "doc_id": chunk_id,
            "segment_id": chunk_id,
            "episode_id": str(item.get("episode_id") or ""),
            "document_id": document_id,
            # document_name_map 查不到本地 document_id 时回退到 source，这里直接填显示名。
            "document_name": title,
            "source": title or anchor.get("filename") or document_id,
            "position": ",".join(str(p) for p in paragraphs),
            "page_number": pages[0] if pages else None,
            "pages": pages,
            "paragraphs": paragraphs,
            "boxes": list(item.get("boxes") or []),
            "anchor": dict(anchor),
            "knowledge_base_id": self.kb_id,
            "knowledge_base_name": "",
            "source_uri": str(anchor.get("source_uri") or ""),
            "dataset": str(item.get("dataset") or "default"),
            "doc_category": str(item.get("doc_category") or ""),
            "cert_id": str(item.get("cert_id") or ""),
            "valid_from": str(item.get("valid_from") or ""),
            "valid_to": str(item.get("valid_to") or ""),
            "zhixu": True,
        }
        return Document(page_content=str(item.get("content") or ""), metadata=metadata)

    async def retrieve(self, query: str, config: RetrievalConfig) -> list[Document]:
        if not self.cfg.zhixu_enabled:
            raise ZhiXuRetrievalError("知序检索未启用")
        if not self.cfg.zhixu_core_url or not self._api_key():
            raise ZhiXuRetrievalError("未配置 ZHIXU_CORE_URL / ZHIXU_API_KEY")

        labels = principal_labels()
        body: dict[str, Any] = {
            "query": query,
            "top_k": min(max(1, config.top_k), max(1, self.cfg.zhixu_top_k)),
        }
        if labels:
            body["principal"] = {"labels": labels}

        headers = {"X-API-Key": self._api_key()}
        actor = current_actor_context()
        if actor and actor.user_id:
            headers["X-Actor"] = actor.user_id

        url = f"{self.cfg.zhixu_core_url.rstrip('/')}{self.cfg.zhixu_query_path}"
        try:
            async with httpx.AsyncClient(timeout=self.cfg.zhixu_timeout_seconds) as client:
                resp = await client.post(url, json=body, headers=headers)
                payload = resp.json()
        except Exception as exc:  # noqa: BLE001 —— 通道异常必须显式失败，不静默降级为本地 RAG
            raise ZhiXuRetrievalError(f"知序通道不可用：{type(exc).__name__}: {exc}") from exc

        if resp.status_code >= 400 or not isinstance(payload, dict) or payload.get("error"):
            detail = (payload or {}).get("error") or f"HTTP {resp.status_code}"
            raise ZhiXuRetrievalError(f"知序检索失败：{detail}")

        items = list((payload.get("data") or {}).get("results") or [])
        if config.score_threshold_enabled:
            items = [i for i in items if float(i.get("score") or 0.0) >= config.score_threshold]
        return [self._document(item) for item in items]
