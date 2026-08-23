"""Preflight reference analysis for destructive V1 resource operations."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from sqlalchemy import select

from app.models.conversation import Conversation, ConversationMessage
from app.models.knowledge import KnowledgeBase, KnowledgeDocument
from app.models.model_config import ModelConfig
from app.models.workflow import Workflow
from app.models.workspace_agent import WorkspaceAgent


def _contains(value: Any, references: set[str]) -> bool:
    if isinstance(value, str):
        return value in references
    if isinstance(value, dict):
        return any(_contains(item, references) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains(item, references) for item in value)
    return False


def _impact(resource_type: str, resource_id: str, items: Iterable[dict[str, str]]) -> dict[str, Any]:
    normalized = sorted(items, key=lambda item: (item["type"], item["id"], item["field"]))
    canonical = json.dumps(
        {"resourceType": resource_type, "resourceId": resource_id, "items": normalized},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return {
        "resourceType": resource_type,
        "resourceId": resource_id,
        "impactHash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "count": len(normalized),
        "items": normalized,
    }


class ResourceImpactService:
    def __init__(self, session):
        self.session = session

    async def file_impact(self, workspace_id: str, file_id: str) -> dict[str, Any]:
        items: list[dict[str, str]] = []
        documents = list(
            (
                await self.session.execute(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.workspace_id == workspace_id,
                        KnowledgeDocument.file_id == file_id,
                    )
                )
            ).scalars()
        )
        for document in documents:
            items.append({"type": "knowledge_document", "id": document.id, "name": document.name, "field": "fileId"})

        workflows = list(
            (await self.session.execute(select(Workflow).where(Workflow.tenant_id == workspace_id))).scalars()
        )
        for workflow in workflows:
            if _contains([workflow.nodes_snapshot, workflow.settings], {file_id}):
                items.append({"type": "workflow", "id": workflow.id, "name": workflow.name, "field": "nodes/settings"})

        agents = list(
            (
                await self.session.execute(select(WorkspaceAgent).where(WorkspaceAgent.workspace_id == workspace_id))
            ).scalars()
        )
        for agent in agents:
            if _contains([agent.draft_spec, agent.published_snapshot], {file_id}):
                items.append({"type": "workspace_agent", "id": agent.id, "name": agent.name, "field": "spec"})

        messages = list(
            (
                await self.session.execute(
                    select(ConversationMessage, Conversation.title)
                    .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
                    .where(Conversation.workspace_id == workspace_id)
                )
            ).all()
        )
        for message, title in messages:
            if _contains(message.metadata_, {file_id}):
                items.append(
                    {
                        "type": "conversation",
                        "id": message.conversation_id,
                        "name": title,
                        "field": "messageMetadata",
                    }
                )
        return _impact("file", file_id, items)

    async def model_impact(self, workspace_id: str, model_id: str) -> dict[str, Any]:
        config = (
            await self.session.execute(
                select(ModelConfig).where(ModelConfig.workspace_id == workspace_id, ModelConfig.id == model_id)
            )
        ).scalar_one_or_none()
        if config is None:
            raise ValueError("模型配置不存在或不属于当前工作区")
        references = {config.id, config.model}
        items: list[dict[str, str]] = []

        knowledge_bases = list(
            (
                await self.session.execute(select(KnowledgeBase).where(KnowledgeBase.workspace_id == workspace_id))
            ).scalars()
        )
        for knowledge_base in knowledge_bases:
            direct_embedding = (
                config.model_type in {"embedding", "text-embedding"}
                and knowledge_base.embedding_provider == config.provider_id
                and knowledge_base.embedding_model == config.model
            )
            json_reference = _contains(
                [knowledge_base.retrieval_config, knowledge_base.graph_extraction_config], references
            )
            if direct_embedding or json_reference:
                items.append(
                    {
                        "type": "knowledge_base",
                        "id": knowledge_base.id,
                        "name": knowledge_base.name,
                        "field": "modelConfig",
                    }
                )

        workflows = list(
            (await self.session.execute(select(Workflow).where(Workflow.tenant_id == workspace_id))).scalars()
        )
        for workflow in workflows:
            if _contains([workflow.nodes_snapshot, workflow.settings], references):
                items.append({"type": "workflow", "id": workflow.id, "name": workflow.name, "field": "nodes/settings"})

        agents = list(
            (
                await self.session.execute(select(WorkspaceAgent).where(WorkspaceAgent.workspace_id == workspace_id))
            ).scalars()
        )
        for agent in agents:
            if _contains([agent.draft_spec, agent.published_snapshot], references):
                items.append({"type": "workspace_agent", "id": agent.id, "name": agent.name, "field": "spec"})
        return _impact("model", model_id, items)

    async def invalidate_file_documents(self, workspace_id: str, file_id: str) -> None:
        documents = list(
            (
                await self.session.execute(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.workspace_id == workspace_id,
                        KnowledgeDocument.file_id == file_id,
                    )
                )
            ).scalars()
        )
        for document in documents:
            document.status = "error"
            document.error_message = "源文件已删除，请重新上传或移除该知识库文档"
