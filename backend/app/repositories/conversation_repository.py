"""Workflow-scoped Agent/Copilot conversation repository."""

from __future__ import annotations

import time
import uuid

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.conversation import Conversation, ConversationMessage

logger = get_logger("repo.conversation")


class ConversationRepository:
    _schema_checked = False

    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_or_create_default(
        self,
        workflow_id: str,
        *,
        workspace_id: str | None = None,
        user_id: str | None = None,
        title: str = "新对话",
    ) -> Conversation:
        await self._ensure_schema()
        existing = await self.get_by_workflow_and_key(workflow_id, "default")
        if existing:
            return existing

        row = Conversation(
            id=f"conv_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            user_id=user_id,
            key="default",
            title=title,
            summary="",
            memory={},
        )
        self._session.add(row)
        await self._session.flush()
        logger.info("Conversation created: id=%s workflow=%s", row.id, workflow_id)
        return row

    async def create(
        self,
        workflow_id: str,
        *,
        workspace_id: str | None = None,
        user_id: str | None = None,
        title: str = "新对话",
        key: str | None = None,
    ) -> Conversation:
        await self._ensure_schema()
        row = Conversation(
            id=f"conv_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            user_id=user_id,
            key=key or f"chat_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}",
            title=title,
            summary="",
            memory={},
        )
        self._session.add(row)
        await self._session.flush()
        logger.info("Conversation created: id=%s workflow=%s key=%s", row.id, workflow_id, row.key)
        return row

    async def get_by_workflow_and_key(self, workflow_id: str, key: str = "default") -> Conversation | None:
        await self._ensure_schema()
        result = await self._session.execute(
            select(Conversation).where(Conversation.workflow_id == workflow_id, Conversation.key == key)
        )
        return result.scalars().first()

    async def get(self, conversation_id: str) -> Conversation | None:
        await self._ensure_schema()
        result = await self._session.execute(select(Conversation).where(Conversation.id == conversation_id))
        return result.scalars().first()

    async def list_by_workflow(self, workflow_id: str) -> list[Conversation]:
        await self._ensure_schema()
        result = await self._session.execute(
            select(Conversation)
            .where(Conversation.workflow_id == workflow_id)
            .order_by(Conversation.updated_at.desc())
        )
        return list(result.scalars().all())

    async def add_message(
        self,
        conversation: Conversation,
        *,
        role: str,
        content: str,
        tool_calls: list | None = None,
        workflow_diff: dict | None = None,
        metadata: dict | None = None,
    ) -> ConversationMessage:
        await self._ensure_schema()
        row = ConversationMessage(
            id=f"msg_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
            conversation_id=conversation.id,
            workflow_id=conversation.workflow_id,
            role=role,
            content=content,
            tool_calls=tool_calls or [],
            workflow_diff=workflow_diff or {},
            metadata_=metadata or {},
        )
        self._session.add(row)
        await self._session.flush()
        await self._session.execute(
            text("UPDATE conversations SET updated_at = NOW() WHERE id = :conversation_id"),
            {"conversation_id": conversation.id},
        )
        logger.info("Conversation message added: id=%s conversation=%s role=%s", row.id, conversation.id, role)
        return row

    async def list_messages(self, conversation_id: str, limit: int = 50) -> list[ConversationMessage]:
        await self._ensure_schema()
        # 先取最近 N 条，再反转为时间正序，确保注入模型的是“最近窗口”而不是“最早窗口”。
        result = await self._session.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(limit)
        )
        return list(reversed(list(result.scalars().all())))

    async def delete_by_workflow(self, workflow_id: str) -> int:
        await self._ensure_schema()
        result = await self._session.execute(
            delete(Conversation).where(Conversation.workflow_id == workflow_id)
        )
        deleted = result.rowcount or 0
        if deleted:
            logger.info("Conversations deleted with workflow: workflow=%s count=%d", workflow_id, deleted)
        return deleted

    async def _ensure_schema(self) -> None:
        if ConversationRepository._schema_checked:
            return

        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id VARCHAR(64) PRIMARY KEY,
                    workflow_id VARCHAR(128) NOT NULL,
                    workspace_id VARCHAR(100),
                    user_id VARCHAR(100),
                    key VARCHAR(100) NOT NULL DEFAULT 'default',
                    title VARCHAR(200) DEFAULT '新对话',
                    summary TEXT DEFAULT '',
                    memory JSONB DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW(),
                    CONSTRAINT uq_conversations_workflow_key UNIQUE (workflow_id, key)
                )
                """
            )
        )
        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id VARCHAR(64) PRIMARY KEY,
                    conversation_id VARCHAR(64) NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    workflow_id VARCHAR(128) NOT NULL,
                    role VARCHAR(20) NOT NULL,
                    content TEXT DEFAULT '',
                    tool_calls JSONB DEFAULT '[]'::jsonb,
                    workflow_diff JSONB DEFAULT '{}'::jsonb,
                    metadata JSONB DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                )
                """
            )
        )

        for ddl in (
            "ALTER TABLE conversations ALTER COLUMN id TYPE VARCHAR(80)",
            "ALTER TABLE conversations ALTER COLUMN workflow_id TYPE VARCHAR(128)",
            "ALTER TABLE conversation_messages ALTER COLUMN id TYPE VARCHAR(80)",
            "ALTER TABLE conversation_messages ALTER COLUMN conversation_id TYPE VARCHAR(80)",
            "ALTER TABLE conversation_messages ALTER COLUMN workflow_id TYPE VARCHAR(128)",
        ):
            await self._session.execute(text(ddl))

        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversations_workflow_id ON conversations(workflow_id)"))
        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id ON conversation_messages(conversation_id)"))
        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversation_messages_workflow_id ON conversation_messages(workflow_id)"))
        ConversationRepository._schema_checked = True
