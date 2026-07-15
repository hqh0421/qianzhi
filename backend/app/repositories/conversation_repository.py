"""Generic Agent/Copilot conversation repository."""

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
        *,
        surface: str,
        scope_type: str,
        scope_id: str,
        workspace_id: str,
        workflow_id: str | None = None,
        user_id: str | None = None,
        title: str = "新对话",
    ) -> Conversation:
        await self._ensure_schema()
        existing = await self.get_by_scope_and_key(
            surface,
            scope_type,
            scope_id,
            workspace_id,
            "default",
        )
        if existing:
            return existing

        row = Conversation(
            id=f"conv_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
            surface=surface,
            scope_type=scope_type,
            scope_id=scope_id,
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
        logger.info("Conversation created: id=%s surface=%s scope=%s/%s", row.id, surface, scope_type, scope_id)
        return row

    async def create(
        self,
        *,
        surface: str,
        scope_type: str,
        scope_id: str,
        workspace_id: str,
        workflow_id: str | None = None,
        user_id: str | None = None,
        title: str = "新对话",
        key: str | None = None,
    ) -> Conversation:
        await self._ensure_schema()
        row = Conversation(
            id=f"conv_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
            surface=surface,
            scope_type=scope_type,
            scope_id=scope_id,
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
        logger.info(
            "Conversation created: id=%s surface=%s scope=%s/%s key=%s",
            row.id,
            surface,
            scope_type,
            scope_id,
            row.key,
        )
        return row

    async def get_by_scope_and_key(
        self,
        surface: str,
        scope_type: str,
        scope_id: str,
        workspace_id: str,
        key: str = "default",
    ) -> Conversation | None:
        await self._ensure_schema()
        result = await self._session.execute(
            select(Conversation).where(
                Conversation.surface == surface,
                Conversation.scope_type == scope_type,
                Conversation.scope_id == scope_id,
                Conversation.workspace_id == workspace_id,
                Conversation.key == key,
            )
        )
        return result.scalars().first()

    async def get(self, conversation_id: str, workspace_id: str) -> Conversation | None:
        await self._ensure_schema()
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_by_workflow(self, workflow_id: str, workspace_id: str) -> list[Conversation]:
        await self._ensure_schema()
        stmt = select(Conversation).where(
            Conversation.workflow_id == workflow_id,
            Conversation.workspace_id == workspace_id,
        )
        result = await self._session.execute(stmt.order_by(Conversation.updated_at.desc()))
        return list(result.scalars().all())

    async def list_by_surface(
        self,
        surface: str,
        workspace_id: str,
        scope_type: str | None = None,
        scope_id: str | None = None,
        limit: int = 50,
    ) -> list[Conversation]:
        """List conversations by surface, optionally filtered by scope."""
        await self._ensure_schema()
        stmt = (
            select(Conversation)
            .where(
                Conversation.surface == surface,
                Conversation.workspace_id == workspace_id,
            )
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        if scope_type:
            stmt = stmt.where(Conversation.scope_type == scope_type)
        if scope_id:
            stmt = stmt.where(Conversation.scope_id == scope_id)
        result = await self._session.execute(stmt)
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
            surface=conversation.surface,
            scope_type=conversation.scope_type,
            scope_id=conversation.scope_id,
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

    async def update_metadata(
        self,
        conversation: Conversation,
        *,
        title: str | None = None,
        summary: str | None = None,
        memory: dict | None = None,
    ) -> Conversation:
        await self._ensure_schema()
        if title is not None:
            conversation.title = title[:200]
        if summary is not None:
            conversation.summary = summary
        if memory is not None:
            conversation.memory = memory
        self._session.add(conversation)
        await self._session.flush()
        await self._session.execute(
            text("UPDATE conversations SET updated_at = NOW() WHERE id = :conversation_id"),
            {"conversation_id": conversation.id},
        )
        logger.info("Conversation metadata updated: id=%s title=%s", conversation.id, title or conversation.title)
        return conversation

    async def list_messages(self, conversation_id: str, workspace_id: str, limit: int = 50) -> list[ConversationMessage]:
        await self._ensure_schema()
        result = await self._session.execute(
            select(ConversationMessage)
            .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
            .where(
                ConversationMessage.conversation_id == conversation_id,
                Conversation.workspace_id == workspace_id,
            )
            .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
            .limit(limit)
        )
        return list(reversed(list(result.scalars().all())))

    async def delete(self, conversation_id: str, workspace_id: str) -> bool:
        """Delete a conversation and its messages by id."""
        await self._ensure_schema()
        # 删除消息
        await self._session.execute(
            delete(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.conversation_id.in_(
                    select(Conversation.id).where(Conversation.workspace_id == workspace_id)
                ),
            )
        )
        # 删除对话
        result = await self._session.execute(
            delete(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.workspace_id == workspace_id,
            )
        )
        deleted = (result.rowcount or 0) > 0
        if deleted:
            logger.info("Conversation deleted: id=%s", conversation_id)
        return deleted

    async def delete_by_workflow(self, workflow_id: str, workspace_id: str) -> int:
        await self._ensure_schema()
        result = await self._session.execute(
            delete(Conversation).where(
                Conversation.workflow_id == workflow_id,
                Conversation.workspace_id == workspace_id,
            )
        )
        deleted = result.rowcount or 0
        if deleted:
            logger.info("Conversations deleted with workflow: workflow=%s count=%d", workflow_id, deleted)
        return deleted

    async def _ensure_schema(self) -> None:
        if ConversationRepository._schema_checked:
            return

        try:
            await self._session.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS conversations (
                        id VARCHAR(64) PRIMARY KEY,
                        surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot',
                        scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow',
                        scope_id VARCHAR(128) NOT NULL DEFAULT '',
                        workflow_id VARCHAR(128),
                        workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                        user_id VARCHAR(100),
                        key VARCHAR(100) NOT NULL DEFAULT 'default',
                        title VARCHAR(200) DEFAULT '新对话',
                        summary TEXT DEFAULT '',
                        memory JSONB DEFAULT '{}'::jsonb,
                        created_at TIMESTAMPTZ DEFAULT NOW(),
                        updated_at TIMESTAMPTZ DEFAULT NOW(),
                        CONSTRAINT uq_conversations_workspace_scope_key
                            UNIQUE (workspace_id, surface, scope_type, scope_id, key)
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
                        surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot',
                        scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow',
                        scope_id VARCHAR(128) NOT NULL DEFAULT '',
                        workflow_id VARCHAR(128),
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
                "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot'",
                "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow'",
                "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT ''",
                "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS workspace_id VARCHAR(36)",
                "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS user_id VARCHAR(100)",
                "ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot'",
                "ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow'",
                "ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT ''",
            ):
                await self._session.execute(text(ddl))

            await self._session.execute(text("UPDATE conversations SET surface = 'workflow_copilot' WHERE surface IS NULL OR surface = ''"))
            await self._session.execute(text("UPDATE conversations SET scope_type = 'workflow' WHERE scope_type IS NULL OR scope_type = ''"))
            await self._session.execute(text("UPDATE conversations SET scope_id = workflow_id WHERE (scope_id IS NULL OR scope_id = '') AND workflow_id IS NOT NULL"))
            await self._session.execute(
                text(
                    """
                    UPDATE conversations AS conversation
                    SET workspace_id = workflow.tenant_id
                    FROM workflows AS workflow
                    JOIN workspaces AS workspace ON workspace.id = workflow.tenant_id
                    WHERE conversation.workflow_id = workflow.id
                      AND conversation.workspace_id IS DISTINCT FROM workflow.tenant_id
                    """
                )
            )
            await self._session.execute(
                text(
                    """
                    UPDATE conversations AS conversation
                    SET workspace_id = 'default'
                    WHERE conversation.workspace_id IS NULL
                       OR conversation.workspace_id = ''
                       OR NOT EXISTS (
                           SELECT 1
                           FROM workspaces AS workspace
                           WHERE workspace.id = conversation.workspace_id
                       )
                    """
                )
            )
            await self._session.execute(text("UPDATE conversation_messages SET surface = 'workflow_copilot' WHERE surface IS NULL OR surface = ''"))
            await self._session.execute(text("UPDATE conversation_messages SET scope_type = 'workflow' WHERE scope_type IS NULL OR scope_type = ''"))
            await self._session.execute(text("UPDATE conversation_messages SET scope_id = workflow_id WHERE (scope_id IS NULL OR scope_id = '') AND workflow_id IS NOT NULL"))

            for ddl in (
                "ALTER TABLE conversations ALTER COLUMN id TYPE VARCHAR(80)",
                "ALTER TABLE conversations ALTER COLUMN workflow_id DROP NOT NULL",
                "ALTER TABLE conversations ALTER COLUMN workflow_id TYPE VARCHAR(128)",
                "ALTER TABLE conversations ALTER COLUMN workspace_id TYPE VARCHAR(36)",
                "ALTER TABLE conversations ALTER COLUMN workspace_id SET NOT NULL",
                "ALTER TABLE conversation_messages ALTER COLUMN id TYPE VARCHAR(80)",
                "ALTER TABLE conversation_messages ALTER COLUMN conversation_id TYPE VARCHAR(80)",
                "ALTER TABLE conversation_messages ALTER COLUMN workflow_id DROP NOT NULL",
                "ALTER TABLE conversation_messages ALTER COLUMN workflow_id TYPE VARCHAR(128)",
            ):
                await self._session.execute(text(ddl))

            await self._session.execute(text("ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_workflow_key"))
            await self._session.execute(text("ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_scope_key"))
            await self._session.execute(text("ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_workspace_scope_key"))
            # Older clients persisted workspace-scoped agents under the literal
            # scope "default". Re-key the rare default-key collision first, then
            # bind every workspace agent conversation to its authoritative
            # workspace_id and keep message scope metadata in sync.
            await self._session.execute(
                text(
                    """
                    UPDATE conversations AS legacy
                    SET key = LEFT(legacy.key || '_legacy_' || legacy.id, 100)
                    WHERE legacy.scope_type = 'workspace'
                      AND legacy.surface IN ('workspace_agent', 'knowledge_agent', 'file_agent')
                      AND legacy.scope_id IS DISTINCT FROM legacy.workspace_id
                      AND EXISTS (
                          SELECT 1
                          FROM conversations AS canonical
                          WHERE canonical.id <> legacy.id
                            AND canonical.workspace_id = legacy.workspace_id
                            AND canonical.surface = legacy.surface
                            AND canonical.scope_type = legacy.scope_type
                            AND canonical.scope_id = legacy.workspace_id
                            AND canonical.key = legacy.key
                      )
                    """
                )
            )
            await self._session.execute(
                text(
                    """
                    UPDATE conversations
                    SET scope_id = workspace_id
                    WHERE scope_type = 'workspace'
                      AND surface IN ('workspace_agent', 'knowledge_agent', 'file_agent')
                      AND scope_id IS DISTINCT FROM workspace_id
                    """
                )
            )
            await self._session.execute(
                text(
                    """
                    UPDATE conversation_messages AS message
                    SET surface = conversation.surface,
                        scope_type = conversation.scope_type,
                        scope_id = conversation.scope_id,
                        workflow_id = conversation.workflow_id
                    FROM conversations AS conversation
                    WHERE message.conversation_id = conversation.id
                      AND (
                          message.surface IS DISTINCT FROM conversation.surface
                          OR message.scope_type IS DISTINCT FROM conversation.scope_type
                          OR message.scope_id IS DISTINCT FROM conversation.scope_id
                          OR message.workflow_id IS DISTINCT FROM conversation.workflow_id
                      )
                    """
                )
            )
            await self._session.execute(
                text(
                    """
                    ALTER TABLE conversations
                    ADD CONSTRAINT uq_conversations_workspace_scope_key
                    UNIQUE (workspace_id, surface, scope_type, scope_id, key)
                    """
                )
            )
            await self._session.execute(
                text(
                    "ALTER TABLE conversations DROP CONSTRAINT IF EXISTS fk_conversations_workspace_id_workspaces"
                )
            )
            await self._session.execute(
                text(
                    """
                    ALTER TABLE conversations
                    ADD CONSTRAINT fk_conversations_workspace_id_workspaces
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                    """
                )
            )

            await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversations_workflow_id ON conversations(workflow_id)"))
            await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id)"))
            await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversations_surface_scope ON conversations(surface, scope_type, scope_id)"))
            await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id ON conversation_messages(conversation_id)"))
            await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversation_messages_workflow_id ON conversation_messages(workflow_id)"))
            await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_conversation_messages_surface_scope ON conversation_messages(surface, scope_type, scope_id)"))
            ConversationRepository._schema_checked = True
        except Exception:
            logger.exception("Failed to ensure conversation schema")
            # 不设置 _schema_checked = True，下次重试
