from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.session_factory import session_factory
from app.models.workflow_tool import WorkflowTool
from app.services.identity_service import append_audit_log
from app.services.workflow_tool_api_key_service import WorkflowToolApiKeyService
from app.services.workflow_tool_service import WorkflowToolService

router = APIRouter()


class ExternalWorkflowRunRequest(BaseModel):
    inputs: dict = Field(default_factory=dict)


def _api_key(authorization: str | None, x_api_key: str | None) -> str:
    if x_api_key:
        return x_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


@router.post("/workflow-apps/{workflow_app_id}/run")
@router.post("/workflow-tools/{workflow_app_id}/run", deprecated=True)
async def run_external_workflow_tool(
    workflow_app_id: str,
    body: ExternalWorkflowRunRequest,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
):
    raw_key = _api_key(authorization, x_api_key)
    if not raw_key:
        raise HTTPException(status_code=401, detail="缺少服务 API Key")
    session = session_factory.create_session()
    try:
        resolved = await WorkflowToolApiKeyService(session).resolve(raw_key, workflow_app_id)
        if resolved is None:
            raise HTTPException(status_code=401, detail="服务 API Key 无效、已撤销或工具不可用")
        _, resolved_tool = resolved
        tool = await session.scalar(
            select(WorkflowTool)
            .options(selectinload(WorkflowTool.revisions))
            .where(WorkflowTool.id == resolved_tool.id)
        )
        if tool is None:
            raise HTTPException(status_code=404, detail="工作流工具不存在")
        definition = WorkflowToolService(session).build_tool_definition(tool)
        try:
            payload = definition.input_model.model_validate(body.inputs).model_dump()
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail="请求 inputs 不符合已发布的输入契约") from exc
        result = await definition.executor(payload, session)
        await append_audit_log(
            session,
            workspace_id=tool.workspace_id,
            actor_id=None,
            action="workflow.app_external_called",
            resource_type="workflow_app",
            resource_id=tool.id,
            metadata={
                "workflowAppId": tool.id,
                "apiKeyId": resolved[0].id,
                "revisionId": tool.active_revision_id,
                "ok": result.ok,
                "runId": result.data.get("runId") if result.data else None,
            },
        )
        await session.commit()
        if not result.ok:
            raise HTTPException(status_code=422, detail=result.summary)
        return result.data
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
