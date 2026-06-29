"""工作流级 Agent/Copilot 会话 API。"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationMessageCreateRequest,
)

logger = get_logger("api.conversation")
router = APIRouter()


class ConversationWrapper(BaseModel):
    conversation: dict


class ConversationListWrapper(BaseModel):
    conversations: list[dict]


class MessageWrapper(BaseModel):
    message: dict


class MessageListWrapper(BaseModel):
    messages: list[dict]


def _conversation_to_dict(row) -> dict:
    return {
        "id": row.id,
        "workflowId": row.workflow_id,
        "workspaceId": row.workspace_id,
        "userId": row.user_id,
        "key": row.key,
        "title": row.title,
        "summary": row.summary or "",
        "memory": row.memory or {},
        "createdAt": row.created_at.isoformat() if row.created_at else "",
        "updatedAt": row.updated_at.isoformat() if row.updated_at else "",
    }


def _message_to_dict(row) -> dict:
    return {
        "id": row.id,
        "conversationId": row.conversation_id,
        "workflowId": row.workflow_id,
        "role": row.role,
        "content": row.content or "",
        "toolCalls": row.tool_calls or [],
        "workflowDiff": row.workflow_diff or {},
        "metadata": row.metadata_ or {},
        "createdAt": row.created_at.isoformat() if row.created_at else "",
    }


@router.get("/workflows/{workflow_id}/conversations")
async def list_conversations(workflow_id: str):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        rows = await repo.list_by_workflow(workflow_id)
        return ConversationListWrapper(conversations=[_conversation_to_dict(row) for row in rows])
    finally:
        await session.close()


@router.post("/workflows/{workflow_id}/conversations/default")
async def get_or_create_default_conversation(workflow_id: str, body: ConversationCreateRequest | None = None):
    session = session_factory.create_session()
    try:
        payload = body or ConversationCreateRequest(workflow_id=workflow_id)
        repo = ConversationRepository(session)
        row = await repo.get_or_create_default(
            workflow_id,
            workspace_id=payload.workspace_id,
            user_id=payload.user_id,
            title=payload.title,
        )
        await session.commit()
        return ConversationWrapper(conversation=_conversation_to_dict(row))
    except Exception:
        await session.rollback()
        logger.exception("Create default conversation failed")
        raise
    finally:
        await session.close()


@router.post("/workflows/{workflow_id}/conversations")
async def create_conversation(workflow_id: str, body: ConversationCreateRequest | None = None):
    session = session_factory.create_session()
    try:
        payload = body or ConversationCreateRequest(workflow_id=workflow_id)
        repo = ConversationRepository(session)
        row = await repo.create(
            workflow_id,
            workspace_id=payload.workspace_id,
            user_id=payload.user_id,
            title=payload.title,
        )
        await session.commit()
        return ConversationWrapper(conversation=_conversation_to_dict(row))
    except Exception:
        await session.rollback()
        logger.exception("Create conversation failed")
        raise
    finally:
        await session.close()


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: str, limit: int = 50):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="会话不存在")
        rows = await repo.list_messages(conversation_id, limit=limit)
        return MessageListWrapper(messages=[_message_to_dict(row) for row in rows])
    finally:
        await session.close()


@router.post("/conversations/{conversation_id}/messages")
async def add_message(conversation_id: str, body: ConversationMessageCreateRequest):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="会话不存在")
        row = await repo.add_message(
            conversation,
            role=body.role,
            content=body.content,
            tool_calls=body.tool_calls,
            workflow_diff=body.workflow_diff,
            metadata=body.metadata,
        )
        await session.commit()
        return MessageWrapper(message=_message_to_dict(row))
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Add conversation message failed")
        raise
    finally:
        await session.close()
