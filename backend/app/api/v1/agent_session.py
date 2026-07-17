"""Generic agent session APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import close_session_safely, session_factory
from app.libs.logging import get_logger
from app.schemas.agent_session import AgentSessionInfo, AgentSessionResolveRequest
from app.services.agent_session_service import resolve_agent_session

logger = get_logger("api.agent_session")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


@router.post("/resolve", response_model=AgentSessionInfo)
async def resolve_session(
    body: AgentSessionResolveRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info(
        "POST /agents/sessions/resolve surface=%s workflow=%s workspace=%s conversation=%s",
        body.surface,
        body.workflow_id or "-",
        body.workspace_id or "-",
        body.conversation_id or "-",
    )
    session = session_factory.create_session()
    try:
        context = await resolve_agent_session(
            session,
            surface=body.surface,
            workflow_id=body.workflow_id,
            workspace_id=current_workspace_id(),
            conversation_id=body.conversation_id,
            title=body.title,
        )
        await session.commit()
        return context.to_info()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        await close_session_safely(session)
