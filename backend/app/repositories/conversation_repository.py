"""Generic Agent/Copilot conversation repository."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.conversation import Conversation, ConversationMessage

logger = get_logger("repo.conversation")


class ConversationRepository:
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
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_by_workflow(self, workflow_id: str, workspace_id: str) -> list[Conversation]:
        stmt = select(Conversation).where(
            Conversation.workflow_id == workflow_id,
            Conversation.workspace_id == workspace_id,
        )
        result = await self._session.execute(
            stmt.order_by(
                Conversation.pinned_at.desc().nullslast(),
                Conversation.updated_at.desc(),
            )
        )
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
        stmt = (
            select(Conversation)
            .where(
                Conversation.surface == surface,
                Conversation.workspace_id == workspace_id,
            )
            .order_by(
                Conversation.pinned_at.desc().nullslast(),
                Conversation.updated_at.desc(),
            )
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

    async def update_list_entry(
        self,
        conversation: Conversation,
        *,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> Conversation:
        if title is not None:
            conversation.title = title.strip()[:200]
        if pinned is not None:
            conversation.pinned_at = datetime.now(UTC) if pinned else None
        self._session.add(conversation)
        await self._session.flush()
        logger.info(
            "Conversation list entry updated: id=%s title=%s pinned=%s",
            conversation.id,
            conversation.title,
            conversation.pinned_at is not None,
        )
        return conversation

    async def list_messages(
        self, conversation_id: str, workspace_id: str, limit: int = 50
    ) -> list[ConversationMessage]:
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

    async def get_message(
        self,
        conversation_id: str,
        message_id: str,
        workspace_id: str,
    ) -> ConversationMessage | None:
        result = await self._session.execute(
            select(ConversationMessage)
            .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
            .where(
                ConversationMessage.id == message_id,
                ConversationMessage.conversation_id == conversation_id,
                Conversation.workspace_id == workspace_id,
            )
        )
        return result.scalars().first()

    async def truncate_from_user_message(
        self,
        conversation: Conversation,
        message: ConversationMessage,
    ) -> int:
        """Delete a user message and the conversation tail after it."""
        if message.conversation_id != conversation.id:
            raise ValueError("消息不属于当前会话")
        if message.role != "user":
            raise ValueError("只能从用户消息回退")

        before_target = or_(
            ConversationMessage.created_at < message.created_at,
            and_(
                ConversationMessage.created_at == message.created_at,
                ConversationMessage.id < message.id,
            ),
        )
        prior_user_result = await self._session.execute(
            select(func.count())
            .select_from(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.role == "user",
                before_target,
            )
        )
        prior_user_count = int(prior_user_result.scalar_one() or 0)

        from_target = or_(
            ConversationMessage.created_at > message.created_at,
            and_(
                ConversationMessage.created_at == message.created_at,
                ConversationMessage.id >= message.id,
            ),
        )
        result = await self._session.execute(
            delete(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation.id,
                from_target,
            )
        )
        deleted = result.rowcount or 0

        conversation.summary = ""
        conversation.memory = {}
        if prior_user_count == 0:
            conversation.title = "新对话"
        self._session.add(conversation)
        await self._session.flush()
        logger.info(
            "Conversation truncated: conversation=%s message=%s deleted=%d",
            conversation.id,
            message.id,
            deleted,
        )
        return deleted

    async def list_assistant_tool_calls_from(
        self,
        conversation: Conversation,
        message: ConversationMessage,
    ) -> list[dict]:
        """裁尾产物收集（模块 02 FR-2）：取将被删除的 assistant 消息上的工具调用。

        消息行 ``tool_calls`` JSONB 承载 {name, arguments, result}——产物分类
        的唯一事实源（agent_tool_executions 账本无 arguments 列，且与会话无
        直接关联）。必须在 ``truncate_from_user_message`` 之前调用。
        """
        from_target = or_(
            ConversationMessage.created_at > message.created_at,
            and_(
                ConversationMessage.created_at == message.created_at,
                ConversationMessage.id >= message.id,
            ),
        )
        result = await self._session.execute(
            select(ConversationMessage.created_at, ConversationMessage.tool_calls)
            .where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.role == "assistant",
                from_target,
            )
            .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
        )
        collected: list[dict] = []
        for row in result.fetchall():
            for call in row.tool_calls or []:
                if isinstance(call, dict) and call.get("name"):
                    collected.append(
                        {
                            "tool": str(call.get("name") or ""),
                            "arguments": call.get("arguments") or {},
                            "result": call.get("result") or {},
                            "messageCreatedAt": row.created_at.isoformat() if row.created_at else None,
                        }
                    )
        return collected

    async def delete(self, conversation_id: str, workspace_id: str) -> bool:
        """Delete a conversation and its messages by id."""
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
