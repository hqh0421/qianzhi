"""Workflow-scoped Agent/Copilot conversation API."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationMessageCreateRequest,
    ConversationUpdateRequest,
)
from app.services import identity_service, workflow_service
from app.services.agent_branch_resolver import AgentBranch, resolve_agent_branch
from app.services.workspace_agent.conversation_rewind import rewind_kernel_thread
from app.utils.datetime import format_datetime

logger = get_logger("api.conversation")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


class ConversationWrapper(BaseModel):
    conversation: dict


class ConversationListWrapper(BaseModel):
    conversations: list[dict]


class MessageWrapper(BaseModel):
    message: dict


class MessageListWrapper(BaseModel):
    messages: list[dict]


def _resolve_create_branch(body: ConversationCreateRequest, workspace_id: str) -> AgentBranch:
    """Derive the persisted scope from authenticated context, never client defaults."""

    return resolve_agent_branch(
        surface=body.surface,
        workflow_id=body.workflow_id,
        workspace_id=workspace_id,
    )


async def _require_workspace_workflow(session, workflow_id: str, workspace_id: str) -> None:
    """Do not persist a conversation that points at another workspace's workflow."""
    workflow = await workflow_service.get_workflow_db(
        session, workflow_id, tenant_id=workspace_id
    )
    if not workflow:
        raise HTTPException(status_code=404, detail="工作流不存在")


def _conversation_to_dict(row) -> dict:
    return {
        "id": row.id,
        "surface": row.surface,
        "scopeType": row.scope_type,
        "scopeId": row.scope_id,
        "workflowId": row.workflow_id,
        "workspaceId": row.workspace_id,
        "userId": row.user_id,
        "key": row.key,
        "title": row.title,
        "summary": row.summary or "",
        "memory": row.memory or {},
        "pinned": row.pinned_at is not None,
        "pinnedAt": format_datetime(row.pinned_at) if row.pinned_at else None,
        "createdAt": format_datetime(row.created_at),
        "updatedAt": format_datetime(row.updated_at),
    }


def _message_to_dict(row) -> dict:
    return {
        "id": row.id,
        "conversationId": row.conversation_id,
        "surface": row.surface,
        "scopeType": row.scope_type,
        "scopeId": row.scope_id,
        "workflowId": row.workflow_id,
        "role": row.role,
        "content": row.content or "",
        "toolCalls": row.tool_calls or [],
        "workflowDiff": row.workflow_diff or {},
        "metadata": row.metadata_ or {},
        "createdAt": format_datetime(row.created_at),
    }


@router.get("/workflows/{workflow_id}/conversations")
async def list_conversations(
    workflow_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        rows = await repo.list_by_workflow(workflow_id, workspace_id=current_workspace_id())
        return ConversationListWrapper(conversations=[_conversation_to_dict(row) for row in rows])
    finally:
        await session.close()


@router.get("/conversations")
async def list_conversations_by_surface(
    surface: str = "workspace_agent",
    scope_type: str | None = None,
    scope_id: str | None = None,
    limit: int = 50,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
):
    """List conversations filtered by surface, scope_type, scope_id."""
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        rows = await repo.list_by_surface(
            surface,
            current_workspace_id(),
            scope_type=scope_type,
            scope_id=scope_id,
            limit=limit,
        )
        return ConversationListWrapper(conversations=[_conversation_to_dict(row) for row in rows])
    finally:
        await session.close()


@router.post("/conversations")
async def create_generic_conversation(body: ConversationCreateRequest, context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")), _csrf: None = Depends(require_csrf_token)):
    """Create a non-default conversation for a generic agent surface."""
    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        branch = _resolve_create_branch(body, workspace_id)
        if branch.workflow_id:
            await _require_workspace_workflow(session, branch.workflow_id, workspace_id)
        repo = ConversationRepository(session)
        row = await repo.create(
            surface=branch.surface,
            scope_type=branch.scope_type,
            scope_id=branch.scope_id or "",
            workflow_id=branch.workflow_id,
            workspace_id=workspace_id,
            user_id=None,
            title=body.title,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=context.user.id if context.user else None,
            action="conversation.created",
            resource_type="conversation",
            resource_id=row.id,
            metadata={"surface": row.surface, "scopeType": row.scope_type, "scopeId": row.scope_id},
        )
        await session.commit()
        logger.info(
            "Generic conversation created: id=%s surface=%s scope=%s/%s",
            row.id,
            branch.surface,
            branch.scope_type,
            branch.scope_id or "",
        )
        return ConversationWrapper(conversation=_conversation_to_dict(row))
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        await session.rollback()
        logger.exception("Create generic conversation failed: %s", str(exc)[:200])
        raise HTTPException(status_code=500, detail=f"创建会话失败: {str(exc)[:200]}")
    finally:
        await session.close()


@router.post("/workflows/{workflow_id}/conversations/default")
async def get_or_create_default_conversation(workflow_id: str, body: ConversationCreateRequest | None = None, context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")), _csrf: None = Depends(require_csrf_token)):
    session = session_factory.create_session()
    try:
        payload = body or ConversationCreateRequest(workflow_id=workflow_id)
        await _require_workspace_workflow(session, workflow_id, current_workspace_id())
        repo = ConversationRepository(session)
        row = await repo.get_or_create_default(
            surface="workflow_copilot",
            scope_type="workflow",
            scope_id=workflow_id,
            workflow_id=workflow_id,
            workspace_id=current_workspace_id(),
            user_id=None,
            title=payload.title,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="conversation.default_resolved",
            resource_type="conversation",
            resource_id=row.id,
            metadata={"workflowId": workflow_id},
        )
        await session.commit()
        await session.refresh(row)
        return ConversationWrapper(conversation=_conversation_to_dict(row))
    except HTTPException:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        logger.exception("Create default conversation failed: %s", str(exc)[:200])
        raise HTTPException(status_code=500, detail=f"创建默认会话失败: {str(exc)[:200]}")
    finally:
        await session.close()


@router.post("/workflows/{workflow_id}/conversations")
async def create_conversation(workflow_id: str, body: ConversationCreateRequest | None = None, context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")), _csrf: None = Depends(require_csrf_token)):
    session = session_factory.create_session()
    try:
        payload = body or ConversationCreateRequest(workflow_id=workflow_id)
        await _require_workspace_workflow(session, workflow_id, current_workspace_id())
        repo = ConversationRepository(session)
        row = await repo.create(
            surface="workflow_copilot",
            scope_type="workflow",
            scope_id=workflow_id,
            workflow_id=workflow_id,
            workspace_id=current_workspace_id(),
            user_id=None,
            title=payload.title,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="conversation.created",
            resource_type="conversation",
            resource_id=row.id,
            metadata={"surface": row.surface, "workflowId": workflow_id},
        )
        await session.commit()
        return ConversationWrapper(conversation=_conversation_to_dict(row))
    except Exception:
        await session.rollback()
        logger.exception("Create conversation failed")
        raise
    finally:
        await session.close()


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")), _csrf: None = Depends(require_csrf_token)):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id, workspace_id=current_workspace_id())
        deleted = await repo.delete(conversation_id, current_workspace_id()) if conversation else False
        if not deleted:
            raise HTTPException(status_code=404, detail="会话不存在")
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="conversation.deleted",
            resource_type="conversation",
            resource_id=conversation_id,
        )
        await session.commit()
        return {"ok": True}
    except HTTPException:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        logger.exception("Delete conversation failed: %s", str(exc)[:200])
        raise HTTPException(status_code=500, detail=f"删除会话失败: {str(exc)[:200]}")
    finally:
        await session.close()


@router.patch("/conversations/{conversation_id}")
async def update_conversation(
    conversation_id: str,
    body: ConversationUpdateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    if body.title is None and body.pinned is None:
        raise HTTPException(status_code=400, detail="请提供需要更新的会话字段")
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="会话名称不能为空")

    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id, workspace_id=workspace_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="会话不存在")
        row = await repo.update_list_entry(
            conversation,
            title=body.title,
            pinned=body.pinned,
        )
        updated_fields = [
            field
            for field, value in (("title", body.title), ("pinned", body.pinned))
            if value is not None
        ]
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=context.user.id if context.user else None,
            action="conversation.updated",
            resource_type="conversation",
            resource_id=conversation_id,
            metadata={"fields": updated_fields},
        )
        await session.commit()
        await session.refresh(row)
        return ConversationWrapper(conversation=_conversation_to_dict(row))
    except HTTPException:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        logger.exception("Update conversation failed: %s", str(exc)[:200])
        raise HTTPException(status_code=500, detail=f"更新会话失败: {str(exc)[:200]}")
    finally:
        await session.close()


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: str,
    limit: int = 50,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id, workspace_id=current_workspace_id())
        if not conversation:
            raise HTTPException(status_code=404, detail="会话不存在")
        rows = await repo.list_messages(conversation_id, current_workspace_id(), limit=limit)
        return MessageListWrapper(messages=[_message_to_dict(row) for row in rows])
    finally:
        await session.close()


@router.post("/conversations/{conversation_id}/messages")
async def add_message(conversation_id: str, body: ConversationMessageCreateRequest, context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")), _csrf: None = Depends(require_csrf_token)):
    session = session_factory.create_session()
    try:
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id, workspace_id=current_workspace_id())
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
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="conversation.message_added",
            resource_type="conversation_message",
            resource_id=row.id,
            metadata={"conversationId": conversation_id, "role": row.role},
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


@router.delete("/conversations/{conversation_id}/messages/{message_id}/tail")
async def truncate_conversation_from_message(
    conversation_id: str,
    message_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """Roll back a conversation to a user message so it can be edited and resent."""
    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        repo = ConversationRepository(session)
        conversation = await repo.get(conversation_id, workspace_id=workspace_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="会话不存在")
        message = await repo.get_message(conversation_id, message_id, workspace_id)
        if not message:
            raise HTTPException(status_code=404, detail="消息不存在")
        if message.role != "user":
            raise HTTPException(status_code=400, detail="只能回退到用户输入")

        deleted = await repo.truncate_from_user_message(conversation, message)
        # 模块 02 FR-1：内核线程同步回拨到裁尾时点（先于消息删除 commit）。
        # 回拨失败 → 整体回滚，不允许"消息删了、上下文没回"的半程状态；
        # commit 失败则是反向错位（上下文已回退、消息未删），重试即可收敛。
        rewind_outcome = await rewind_kernel_thread(
            workspace_id,
            conversation_id,
            context.user.id if context.user else None,
            message.created_at,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=context.user.id if context.user else None,
            action="conversation.rewound",
            resource_type="conversation_message",
            resource_id=message_id,
            metadata={
                "conversationId": conversation_id,
                "deletedCount": deleted,
                "kernelRewound": rewind_outcome.get("rewound", False),
                "kernelCheckpointId": rewind_outcome.get("checkpointId"),
                "kernelThreadDeleted": rewind_outcome.get("threadDeleted", False),
                "kernelRewindSkipped": rewind_outcome.get("skipped"),
            },
        )
        await session.commit()
        return {"ok": True, "deletedCount": deleted, "kernelRewound": rewind_outcome.get("rewound", False)}
    except HTTPException:
        await session.rollback()
        raise
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        await session.rollback()
        logger.exception("Truncate conversation failed: %s", str(exc)[:200])
        raise HTTPException(status_code=500, detail=f"回退会话失败: {str(exc)[:200]}")
    finally:
        await session.close()
