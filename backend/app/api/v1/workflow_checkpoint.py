"""工作流检查点 API：创建、列出、恢复、删除检查点。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.services.workflow_checkpoint_service import WorkflowCheckpointService

logger = get_logger("api.workflow_checkpoint")
router = APIRouter(
    prefix="/workflows/checkpoints",
    tags=["workflow_checkpoints"],
    dependencies=[Depends(current_workspace_context)],
)


class CreateCheckpointRequest(BaseModel):
    workflow_id: str = Field(..., description="工作流 ID")
    conversation_id: str | None = Field(None, description="关联的会话 ID")
    message_id: str | None = Field(None, description="关联的消息 ID")
    label: str = Field("", description="检查点标签")


class CreateCheckpointResponse(BaseModel):
    id: str
    workflowId: str
    conversationId: str | None
    messageId: str | None
    label: str
    nodeCount: int
    edgeCount: int
    createdAt: str | None


class CheckpointListItem(BaseModel):
    id: str
    workflowId: str
    conversationId: str | None
    messageId: str | None
    label: str
    createdAt: str | None


class RevertResponse(BaseModel):
    workflowId: str
    checkpointId: str
    revertedAt: str
    nodeCount: int
    edgeCount: int


@router.post("", response_model=CreateCheckpointResponse)
async def create_checkpoint(
    request: CreateCheckpointRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """创建一个新的工作流检查点。"""
    session = session_factory.create_session()
    try:
        service = WorkflowCheckpointService(session)
        result = await service.create_checkpoint(
            workflow_id=request.workflow_id,
            conversation_id=request.conversation_id,
            message_id=request.message_id,
            label=request.label,
            tenant_id=current_workspace_id(),
        )
        if result is None:
            raise HTTPException(status_code=404, detail="工作流不存在")

        await session.commit()
        logger.info(
            "Checkpoint created: id=%s workflow=%s",
            result["id"], result["workflowId"],
        )
        return result
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Create checkpoint failed")
        raise
    finally:
        await session.close()


@router.get("", response_model=list[CheckpointListItem])
async def list_checkpoints(
    conversation_id: str | None = None,
    workflow_id: str | None = None,
    limit: int = 50,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
):
    """列出检查点。可以通过 conversation_id 或 workflow_id 过滤。"""
    if not conversation_id and not workflow_id:
        raise HTTPException(
            status_code=400,
            detail="必须提供 conversation_id 或 workflow_id",
        )

    session = session_factory.create_session()
    try:
        service = WorkflowCheckpointService(session)
        return await service.list_checkpoints(
            conversation_id=conversation_id,
            workflow_id=workflow_id,
            limit=limit,
            tenant_id=current_workspace_id(),
        )
    finally:
        await session.close()


@router.post("/{checkpoint_id}/revert", response_model=RevertResponse)
async def revert_to_checkpoint(
    checkpoint_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """恢复工作流到指定的检查点。

    恢复后，检查点会被删除（类似 Sim 的行为）。
    """
    session = session_factory.create_session()
    try:
        service = WorkflowCheckpointService(session)
        result = await service.revert_to_checkpoint(checkpoint_id, tenant_id=current_workspace_id())
        if result is None:
            raise HTTPException(status_code=404, detail="检查点不存在")

        await session.commit()
        logger.info(
            "Workflow reverted: checkpoint=%s workflow=%s",
            checkpoint_id, result["workflowId"],
        )
        return result
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Revert checkpoint failed")
        raise
    finally:
        await session.close()


@router.delete("/{checkpoint_id}")
async def delete_checkpoint(
    checkpoint_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """删除指定的检查点。"""
    session = session_factory.create_session()
    try:
        service = WorkflowCheckpointService(session)
        deleted = await service.delete_checkpoint(checkpoint_id, tenant_id=current_workspace_id())
        if not deleted:
            raise HTTPException(status_code=404, detail="检查点不存在")

        await session.commit()
        logger.info("Checkpoint deleted: id=%s", checkpoint_id)
        return {"success": True, "id": checkpoint_id}
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Delete checkpoint failed")
        raise
    finally:
        await session.close()
