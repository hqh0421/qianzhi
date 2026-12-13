"""Fixed-flow assistant entry point for published Workflow Apps."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.models.workflow_tool import WorkflowTool
from app.services.identity_service import append_audit_log
from app.services.workflow_tool_service import WorkflowToolService

router = APIRouter(dependencies=[Depends(current_workspace_context)])


class WorkflowAppRunRequest(BaseModel):
    inputs: dict = Field(default_factory=dict)


@router.post("/{workflow_app_id}/run")
async def run_workflow_app_assistant(
    workflow_app_id: str,
    body: WorkflowAppRunRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """Run one fixed published workflow without AgentRuntime planning or routing."""
    session = session_factory.create_session()
    try:
        app = await session.scalar(
            select(WorkflowTool)
            .options(selectinload(WorkflowTool.revisions))
            .where(
                WorkflowTool.id == workflow_app_id,
                WorkflowTool.workspace_id == current_workspace_id(),
                WorkflowTool.enabled.is_(True),
                WorkflowTool.assistant_enabled.is_(True),
            )
        )
        if app is None:
            raise HTTPException(status_code=404, detail="流程助手不存在、未启用或无权访问")
        definition = WorkflowToolService(session).build_tool_definition(app, queue_surface=None)
        try:
            payload = definition.input_model.model_validate(body.inputs).model_dump()
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail="请求 inputs 不符合已发布的输入契约") from exc
        result = await definition.executor(payload, session)
        await append_audit_log(
            session,
            workspace_id=app.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="workflow.app_assistant_called",
            resource_type="workflow_app",
            resource_id=app.id,
            metadata={
                "revisionId": app.active_revision_id,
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
