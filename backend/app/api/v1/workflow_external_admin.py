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
from app.services.identity_service import append_audit_log
from app.services.workflow_tool_api_key_service import WorkflowToolApiKeyService
from app.services.workflow_tool_service import WorkflowToolService

router = APIRouter(dependencies=[Depends(current_workspace_context)])


class CreateWorkflowToolApiKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def _serialize(item) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "keyPrefix": item.key_prefix,
        "enabled": item.enabled,
        "lastUsedAt": item.last_used_at.isoformat() if item.last_used_at else None,
        "createdAt": item.created_at.isoformat() if item.created_at else "",
    }


@router.get("/{workflow_id}/tool-publications/api-keys")
async def list_workflow_tool_api_keys(
    workflow_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
):
    session = session_factory.create_session()
    try:
        tool = await WorkflowToolService(session).get_by_workflow(current_workspace_id(), workflow_id)
        if tool is None:
            raise HTTPException(status_code=404, detail="工作流尚未发布为流程应用")
        return {
            "keys": [
                _serialize(item)
                for item in await WorkflowToolApiKeyService(session).list(current_workspace_id(), tool.id)
            ]
        }
    finally:
        await session.close()


@router.post("/{workflow_id}/tool-publications/api-keys")
async def create_workflow_tool_api_key(
    workflow_id: str,
    body: CreateWorkflowToolApiKeyRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        tool = await WorkflowToolService(session).get_by_workflow(current_workspace_id(), workflow_id)
        if tool is None:
            raise HTTPException(status_code=404, detail="工作流尚未发布为流程应用")
        if not tool.api_enabled:
            raise HTTPException(status_code=409, detail="请先开启流程应用的 External API 入口")
        item, raw_key = await WorkflowToolApiKeyService(session).create(
            workspace_id=current_workspace_id(),
            workflow_tool_id=tool.id,
            name=body.name,
            actor_user_id=context.user.id if context.user else None,
        )
        await append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.tool_api_key_created",
            resource_type="workflow_tool_api_key",
            resource_id=item.id,
            metadata={"workflowToolId": tool.id, "name": item.name},
        )
        await session.commit()
        return {"apiKey": raw_key, "key": _serialize(item)}
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.delete("/{workflow_id}/tool-publications/api-keys/{key_id}")
async def revoke_workflow_tool_api_key(
    workflow_id: str,
    key_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        tool = await WorkflowToolService(session).get_by_workflow(current_workspace_id(), workflow_id)
        if tool is None or not await WorkflowToolApiKeyService(session).revoke(current_workspace_id(), tool.id, key_id):
            raise HTTPException(status_code=404, detail="服务 API Key 不存在")
        await append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.tool_api_key_revoked",
            resource_type="workflow_tool_api_key",
            resource_id=key_id,
            metadata={"workflowToolId": tool.id},
        )
        await session.commit()
        return {"ok": True}
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
