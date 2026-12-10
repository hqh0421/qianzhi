"""工作流 API：列表、生成、执行。"""

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.config import settings
from app.core.agent.node_catalog import build_exposed_node_catalog
from app.core.agent.node_catalog import get_node_schema as build_node_schema_by_type
from app.core.nodes import create_default_node_registry
from app.core.workflow import WorkflowValidationError
from app.core.workflow.guardrails import WorkflowGateError, validate_workflow_for_persistence
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.repositories.workflow_run_queue_repository import QueueRecordMissingError, QueueStatusError
from app.repositories.workflow_run_repository import WorkflowRunRepository
from app.schemas.agent_chat import AgentChatRequest
from app.schemas.copilot import (
    WorkflowCopilotEditRequest,
    WorkflowCopilotEditResponse,
    WorkflowPreviewCancelRequest,
    WorkflowPreviewCancelResponse,
    WorkflowPreviewConfirmRequest,
    WorkflowPreviewConfirmResponse,
)
from app.schemas.workflow import (
    WorkflowApprovalRequest,
    WorkflowAppSurfaceUpdateRequest,
    WorkflowGenerateRequest,
    WorkflowListEntryUpdateRequest,
    WorkflowListResponse,
    WorkflowNodeDefinitionListResponse,
    WorkflowNodeDefinitionSchema,
    WorkflowRunRequest,
    WorkflowSaveRequest,
    WorkflowToolListResponse,
    WorkflowToolPreviewResponse,
    WorkflowToolPublishRequest,
    WorkflowToolResponse,
    WorkflowToolUpdateRequest,
)
from app.services import agent_chat_service, identity_service, workflow_preview_service, workflow_service
from app.services.model_service import ModelConfigService
from app.services.workflow_tool_service import WorkflowToolService, serialize_workflow_tool

logger = get_logger("api.workflow")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


class WorkflowGenerateWrapper(BaseModel):
    workflow: dict | None = None


class WorkflowRunWrapper(BaseModel):
    run: dict | None = None


class WorkflowCopilotEditWrapper(BaseModel):
    result: WorkflowCopilotEditResponse


@router.get("", response_model=WorkflowListResponse)
async def list_workflows():
    session = session_factory.create_session()
    try:
        workflows = await workflow_service.list_workflows_db(session, tenant_id=current_workspace_id())
        await session.commit()
    except Exception as e:
        await session.rollback()
        logger.warning("DB list_workflows failed, fallback memory: %s", str(e)[:160])
        workflows = workflow_service.list_workflows()
    finally:
        await session.close()
    logger.info("GET /workflows -> %d workflows", len(workflows))
    return WorkflowListResponse(workflows=workflows)


@router.get("/node-schemas", response_model=WorkflowNodeDefinitionListResponse)
async def list_node_schemas():
    registry = create_default_node_registry()
    nodes = build_exposed_node_catalog(registry)
    return WorkflowNodeDefinitionListResponse(
        nodes=[WorkflowNodeDefinitionSchema.model_validate(node) for node in nodes]
    )


@router.get("/tool-publications", response_model=WorkflowToolListResponse)
async def list_workflow_tools(_: WorkspaceContext = Depends(require_workspace_capability("workflow.run"))):
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tools = await service.list_tools(current_workspace_id())
        payload = []
        for tool in tools:
            preview = await service.preview(current_workspace_id(), tool.source_workflow_id)
            payload.append(serialize_workflow_tool(tool, preview["sourceWorkflowHash"]))
        await session.commit()
        return WorkflowToolListResponse(tools=payload)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        await session.close()


@router.post("/{workflow_id}/tool-publications/preview", response_model=WorkflowToolPreviewResponse)
async def preview_workflow_tool(
    workflow_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        result = await WorkflowToolService(session).preview(current_workspace_id(), workflow_id)
        await session.commit()
        return WorkflowToolPreviewResponse.model_validate(result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        await session.close()


@router.get("/{workflow_id}/tool-publications", response_model=WorkflowToolResponse)
async def get_workflow_tool(
    workflow_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
):
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tool = await service.get_by_workflow(current_workspace_id(), workflow_id)
        if not tool:
            raise HTTPException(status_code=404, detail="工作流尚未发布为工具")
        preview = await service.preview(current_workspace_id(), workflow_id)
        await session.commit()
        return WorkflowToolResponse.model_validate(serialize_workflow_tool(tool, preview["sourceWorkflowHash"]))
    finally:
        await session.close()


@router.post("/{workflow_id}/tool-publications", response_model=WorkflowToolResponse)
async def publish_workflow_tool(
    workflow_id: str,
    body: WorkflowToolPublishRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tool = await service.publish(
            current_workspace_id(),
            workflow_id,
            tool_key=body.tool_key,
            display_name=body.display_name,
            description=body.description,
            version=body.version,
            expected_source_hash=body.source_workflow_hash,
            actor_user_id=context.user.id if context.user else None,
            tool_enabled=body.tool_enabled,
            assistant_enabled=body.assistant_enabled,
            api_enabled=body.api_enabled,
            assistant_welcome_message=body.assistant_welcome_message,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.tool_published",
            resource_type="workflow_tool",
            resource_id=tool.id,
            metadata={"workflowId": workflow_id, "revisionId": tool.active_revision_id, "toolKey": tool.tool_key},
        )
        preview = await service.preview(current_workspace_id(), workflow_id)
        await session.commit()
        return WorkflowToolResponse.model_validate(serialize_workflow_tool(tool, preview["sourceWorkflowHash"]))
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        await session.close()


@router.patch("/{workflow_id}/tool-publications", response_model=WorkflowToolResponse)
async def update_workflow_tool(
    workflow_id: str,
    body: WorkflowToolUpdateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tool = await service.get_by_workflow(current_workspace_id(), workflow_id)
        if not tool:
            raise HTTPException(status_code=404, detail="工作流尚未发布为工具")
        await service.update(
            tool,
            display_name=body.display_name,
            description=body.description,
            enabled=body.enabled,
            actor_user_id=context.user.id if context.user else None,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.tool_updated",
            resource_type="workflow_tool",
            resource_id=tool.id,
            metadata={"enabled": tool.enabled},
        )
        preview = await service.preview(current_workspace_id(), workflow_id)
        await session.commit()
        return WorkflowToolResponse.model_validate(serialize_workflow_tool(tool, preview["sourceWorkflowHash"]))
    finally:
        await session.close()


@router.patch("/{workflow_id}/tool-publications/surfaces", response_model=WorkflowToolResponse)
async def update_workflow_app_surfaces(
    workflow_id: str,
    body: WorkflowAppSurfaceUpdateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    if all(
        value is None
        for value in (body.tool_enabled, body.assistant_enabled, body.api_enabled, body.assistant_welcome_message)
    ):
        raise HTTPException(status_code=400, detail="请提供至少一个流程应用入口配置")
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tool = await service.get_by_workflow(current_workspace_id(), workflow_id)
        if not tool:
            raise HTTPException(status_code=404, detail="工作流尚未发布为流程应用")
        if tool.enabled:
            raise HTTPException(status_code=409, detail="请先停用流程应用，再调整调用入口")
        await service.update_surfaces(
            tool,
            tool_enabled=body.tool_enabled,
            assistant_enabled=body.assistant_enabled,
            api_enabled=body.api_enabled,
            assistant_welcome_message=body.assistant_welcome_message,
            actor_user_id=context.user.id if context.user else None,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.app_surfaces_updated",
            resource_type="workflow_app",
            resource_id=tool.id,
            metadata={
                "toolEnabled": tool.tool_enabled,
                "assistantEnabled": tool.assistant_enabled,
                "apiEnabled": tool.api_enabled,
            },
        )
        preview = await service.preview(current_workspace_id(), workflow_id)
        await session.commit()
        return WorkflowToolResponse.model_validate(serialize_workflow_tool(tool, preview["sourceWorkflowHash"]))
    except HTTPException:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.delete("/{workflow_id}/tool-publications")
async def unpublish_workflow_tool(
    workflow_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tool = await service.get_by_workflow(current_workspace_id(), workflow_id)
        if not tool:
            raise HTTPException(status_code=404, detail="工作流尚未发布为工具")
        tool_id = tool.id
        await service.unpublish(tool)
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.tool_unpublished",
            resource_type="workflow_tool",
            resource_id=tool_id,
            metadata={"workflowId": workflow_id},
        )
        await session.commit()
        return {"ok": True}
    except HTTPException:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/{workflow_id}/tool-publications/revisions/{revision_id}/activate", response_model=WorkflowToolResponse)
async def activate_workflow_tool_revision(
    workflow_id: str,
    revision_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.publish_tool")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = WorkflowToolService(session)
        tool = await service.get_by_workflow(current_workspace_id(), workflow_id)
        if not tool:
            raise HTTPException(status_code=404, detail="工作流尚未发布为工具")
        await service.activate_revision(tool, revision_id, context.user.id if context.user else None)
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.tool_revision_activated",
            resource_type="workflow_tool",
            resource_id=tool.id,
            metadata={"revisionId": revision_id},
        )
        preview = await service.preview(current_workspace_id(), workflow_id)
        await session.commit()
        return WorkflowToolResponse.model_validate(serialize_workflow_tool(tool, preview["sourceWorkflowHash"]))
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        await session.close()


@router.get("/node-schemas/{node_type}", response_model=WorkflowNodeDefinitionSchema)
async def get_node_schema(node_type: str):
    registry = create_default_node_registry()
    node = build_node_schema_by_type(node_type, registry)
    if not node:
        raise HTTPException(status_code=404, detail=f"Node schema {node_type} not found")
    return WorkflowNodeDefinitionSchema.model_validate(node)


@router.get("/runs")
async def list_all_workflow_runs(
    limit: int = 50,
    workflow_id: str | None = None,
    status: str | None = None,
    search: str = "",
    sort: str = "created_at",
    order: str = "desc",
):
    logger.info(
        "GET /workflows/runs limit=%d workflow=%s status=%s search=%s sort=%s order=%s",
        limit,
        workflow_id or "-",
        status or "-",
        search[:80],
        sort,
        order,
    )
    session = session_factory.create_session()
    try:
        safe_limit = min(max(limit, 1), 200)
        runs = await workflow_service.list_all_workflow_runs_db(
            session,
            limit=safe_limit,
            tenant_id=current_workspace_id(),
            workflow_id=workflow_id,
            status=status if status and status != "all" else None,
            search=search.strip() or None,
            sort=sort,
            order="asc" if order == "asc" else "desc",
        )
        await session.commit()
        return {"runs": runs}
    except Exception:
        await session.rollback()
        logger.exception("List all workflow runs failed")
        raise
    finally:
        await session.close()


@router.get("/{workflow_id}")
async def get_workflow(workflow_id: str):
    logger.info("GET /workflows/%s", workflow_id)
    session = session_factory.create_session()
    try:
        workflow = await workflow_service.get_workflow_db(session, workflow_id, tenant_id=current_workspace_id())
        await session.commit()
    except Exception as e:
        await session.rollback()
        logger.warning("DB get_workflow failed, fallback memory: %s", str(e)[:160])
        workflow = workflow_service.get_workflow(workflow_id)
    finally:
        await session.close()
    if not workflow:
        logger.warning("Workflow %s not found", workflow_id)
        return {"error": f"Workflow {workflow_id} not found"}
    return workflow


@router.get("/{workflow_id}/runs")
async def list_workflow_runs(workflow_id: str, limit: int = 20):
    logger.info("GET /workflows/%s/runs limit=%d", workflow_id, limit)
    session = session_factory.create_session()
    try:
        runs = await workflow_service.list_workflow_runs_db(
            session, workflow_id, limit=limit, tenant_id=current_workspace_id()
        )
        await session.commit()
        return {"runs": runs}
    except Exception:
        await session.rollback()
        logger.exception("List workflow runs failed")
        raise
    finally:
        await session.close()


@router.get(
    "/runs/{run_id}",
    dependencies=[Depends(require_workspace_capability("workflow.run"))],
)
async def get_workflow_run_detail(run_id: str):
    """运行详情轮询端点（V30-WP-03-2 AC2：queued 模式下轮询至终态）。"""
    session = session_factory.create_session()
    try:
        repository = WorkflowRunRepository(session)
        run = await repository.get(run_id, tenant_id=current_workspace_id())
        if run is None:
            raise HTTPException(status_code=404, detail="Workflow run not found")
        # 行内联投影（与既有 runs 列表同口径的 camelCase 形状）
        return {
            "id": run.id,
            "workflowId": run.workflow_id,
            "workflowName": run.workflow_name,
            "workflowHash": run.workflow_hash or "",
            "targetNodeId": run.target_node_id or "",
            "status": run.status,
            "input": run.input,
            "output": run.output,
            "steps": run.steps or [],
            "progress": len(run.steps or []),
            "model": run.model,
            "tokens": run.tokens,
            "durationMs": run.duration_ms,
            "createdAt": run.created_at.isoformat() if run.created_at else "",
            "actorUserId": run.actor_user_id,
            "approvalId": run.approval_id,
            "approvalStatus": run.approval_status or "",
            "error": "",
        }
    finally:
        await session.close()


@router.get("/runs/{run_id}/steps")
async def get_workflow_run_steps(run_id: str):
    logger.info("GET /workflows/runs/%s/steps", run_id)
    session = session_factory.create_session()
    try:
        result = await workflow_service.get_workflow_run_steps_db(session, run_id, tenant_id=current_workspace_id())
        await session.commit()
        if not result:
            return {"error": f"Workflow run {run_id} not found"}
        return result
    except Exception:
        await session.rollback()
        logger.exception("Get workflow run steps failed")
        raise
    finally:
        await session.close()


@router.post("/runs/{run_id}/approval")
async def resolve_workflow_run_approval(
    run_id: str,
    body: WorkflowApprovalRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """Approve or reject a paused workflow integration write action.

    03-5（durable approval）：队列持有的运行（worker 执行到审批节点后落库释放）批准后重新
    入队，由任一 worker 续跑——响应 ``run.status == "queued"``；inprocess 模式保持既有进程内
    续跑（同步返回终态）。过期审批（run 已 expired，不可重试）→ 410 并留审计；运行正由
    worker 收口审批等待（leased，可稍后重试）→ 409。
    """
    session = session_factory.create_session()
    try:
        result = await workflow_service.resume_workflow_run(
            session=session,
            run_id=run_id,
            workspace_id=current_workspace_id(),
            actor_user_id=context.user.id if context.user else "",
            approval_id=body.approval_id,
            decision=body.decision,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.run_approval_resolved",
            resource_type="workflow_run",
            resource_id=run_id,
            metadata={"decision": body.decision, "approvalId": body.approval_id},
        )
        await session.commit()
        return {"run": result}
    except workflow_service.WorkflowApprovalExpiredError as exc:
        # 03-5 AC4：过期审批的批准/拒绝尝试被拒——留审计（仿既有 approval 审计）。服务侧若在
        # 本次调用内完成过期收口（到期未及扫描的窗口），其写入随本事务提交后应答 410
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.run_approval_denied",
            resource_type="workflow_run",
            resource_id=run_id,
            metadata={"decision": body.decision, "approvalId": body.approval_id, "reason": "approval_expired"},
        )
        await session.commit()
        raise HTTPException(status_code=410, detail=str(exc)) from exc
    except QueueStatusError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        await session.rollback()
        logger.exception("Resolve workflow approval failed")
        raise
    finally:
        await session.close()


@router.post("/runs/{run_id}/cancel")
async def cancel_workflow_run(
    run_id: str,
    _context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    if workflow_service.cancel_active_workflow_run(run_id, current_workspace_id()):
        return {"ok": True, "runId": run_id, "status": "cancelling"}
    # V30-WP-03-4 跨实例取消：本进程无活动执行（queued 模式的 run 在 worker 进程）
    # → 请求落库（queued 行直接终态 / leased 行置标志位），持有租约的 worker 在
    # 下一个检查点停机。无队列记录（inprocess 模式已结束/未知 run）保持既有 409 口径。
    session = session_factory.create_session()
    try:
        row = await workflow_service.request_workflow_run_cancel(
            session=session, run_id=run_id, workspace_id=current_workspace_id()
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=_context.user.id if _context.user else None,
            action="workflow.run.cancel_requested",
            resource_type="workflow_run",
            resource_id=run_id,
            metadata={"queueStatus": row.status, "channel": "queue"},
        )
        await session.commit()
    except QueueRecordMissingError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="运行不存在、已结束或不在当前服务进程") from exc
    except QueueStatusError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Cancel workflow run failed")
        raise
    finally:
        await session.close()
    return {"ok": True, "runId": run_id, "status": "cancelled" if row.status == "cancelled" else "cancelling"}


@router.post("/runs/{run_id}/pause")
async def pause_workflow_run(
    run_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """暂停运行（V30-WP-03-4 跨实例 lifecycle）：请求落库——未认领的 run 立即
    paused；执行中的 run 由 worker 在安全点落续跑基准后释放（响应 pausing）。
    记录不存在/不属于本工作区 → 404；非 queued/leased 状态（已暂停、终态）→ 409。
    """
    session = session_factory.create_session()
    try:
        row = await workflow_service.request_workflow_run_pause(
            session=session, run_id=run_id, workspace_id=current_workspace_id()
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.run.pause_requested",
            resource_type="workflow_run",
            resource_id=run_id,
            metadata={"queueStatus": row.status},
        )
        await session.commit()
    except QueueRecordMissingError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail="Workflow run not found") from exc
    except QueueStatusError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Pause workflow run failed")
        raise
    finally:
        await session.close()
    return {"ok": True, "runId": run_id, "status": "paused" if row.status == "paused" else "pausing"}


@router.post("/runs/{run_id}/resume")
async def resume_workflow_run(
    run_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """恢复已暂停的运行（V30-WP-03-4）：paused → queued 重新入队，任一 worker 认领
    后经队列保存的续跑基准续跑（已完成步骤不重跑）。
    记录不存在/不属于本工作区 → 404；非 paused 状态 → 409。
    """
    session = session_factory.create_session()
    try:
        row = await workflow_service.request_workflow_run_resume(
            session=session, run_id=run_id, workspace_id=current_workspace_id()
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.run.resumed",
            resource_type="workflow_run",
            resource_id=run_id,
            metadata={"queueStatus": row.status, "attempt": row.attempt},
        )
        await session.commit()
    except QueueRecordMissingError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail="Workflow run not found") from exc
    except QueueStatusError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Resume workflow run failed")
        raise
    finally:
        await session.close()
    return {"ok": True, "runId": run_id, "status": "queued"}


@router.post("/runs/{run_id}/retry")
async def retry_workflow_run(
    run_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        result = await workflow_service.retry_workflow_run(
            session=session,
            run_id=run_id,
            workspace_id=current_workspace_id(),
            actor_user_id=context.user.id if context.user else "",
        )
        await session.commit()
        return WorkflowRunWrapper(run=result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await session.close()


@router.put("/{workflow_id}/state")
async def save_workflow_state(
    workflow_id: str,
    body: WorkflowSaveRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("PUT /workflows/%s/state nodes=%d edges=%d", workflow_id, len(body.nodes), len(body.edges))
    workflow = body.model_dump(by_alias=True)
    workflow["id"] = workflow_id

    session = session_factory.create_session()
    try:
        saved = await workflow_service.save_workflow_db(session, workflow, tenant_id=current_workspace_id())
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.saved",
            resource_type="workflow",
            resource_id=workflow_id,
            metadata={"nodeCount": len(body.nodes), "edgeCount": len(body.edges)},
        )
        await session.commit()
        return {"workflow": saved}
    except WorkflowGateError as e:
        await session.rollback()
        logger.warning("Save workflow state blocked: %s", str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        await session.rollback()
        logger.exception("Save workflow state failed")
        raise
    finally:
        await session.close()


async def _load_model_config():
    """尝试从 DB 读取模型配置，失败返回 None。"""
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(current_workspace_id())
        await session.commit()
        return config
    except Exception as e:
        await session.rollback()
        logger.warning("Failed to load model config: %s", str(e)[:100])
        return None
    finally:
        await session.close()


@router.delete("/{workflow_id}")
async def delete_workflow(
    workflow_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.delete")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("DELETE /workflows/%s", workflow_id)
    session = session_factory.create_session()
    try:
        published_tool = await WorkflowToolService(session).get_by_workflow(current_workspace_id(), workflow_id)
        if published_tool:
            raise HTTPException(status_code=409, detail="该工作流已发布为工具，请先停用并解除发布后再删除")
        deleted = await workflow_service.delete_workflow_db(session, workflow_id, tenant_id=current_workspace_id())
        if deleted:
            await identity_service.append_audit_log(
                session,
                workspace_id=current_workspace_id(),
                actor_id=context.user.id if context.user else None,
                action="workflow.deleted",
                resource_type="workflow",
                resource_id=workflow_id,
            )
        await session.commit()
        if not deleted:
            return {"error": f"Workflow {workflow_id} not found"}
        return {"ok": True}
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Delete workflow failed")
        raise
    finally:
        await session.close()


@router.patch("/{workflow_id}")
async def update_workflow_list_entry(
    workflow_id: str,
    body: WorkflowListEntryUpdateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    if body.name is None and body.pinned is None:
        raise HTTPException(status_code=400, detail="请提供需要更新的工作流字段")
    if body.name is not None and not body.name.strip():
        raise HTTPException(status_code=400, detail="工作流名称不能为空")

    session = session_factory.create_session()
    try:
        updated = await workflow_service.update_workflow_list_entry_db(
            session,
            workflow_id,
            tenant_id=current_workspace_id(),
            name=body.name,
            pinned=body.pinned,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="工作流不存在")
        updated_fields = [field for field, value in (("name", body.name), ("pinned", body.pinned)) if value is not None]
        if body.name is not None:
            audit_action = "workflow.updated"
        else:
            audit_action = "workflow.pinned" if body.pinned else "workflow.unpinned"
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action=audit_action,
            resource_type="workflow",
            resource_id=workflow_id,
            metadata={"fields": updated_fields},
        )
        await session.commit()
        return {"workflow": updated}
    except HTTPException:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        logger.exception("Update workflow list entry failed: %s", str(exc)[:200])
        raise HTTPException(status_code=500, detail=f"更新工作流失败: {str(exc)[:200]}")
    finally:
        await session.close()


@router.post("/{workflow_id}/autolayout")
async def autolayout_workflow(
    workflow_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """自动调整工作流节点布局（对齐 Sim autolayout API）。"""
    from app.core.workflow.autolayout import apply_autolayout_async

    logger.info("POST /workflows/%s/autolayout", workflow_id)
    session = session_factory.create_session()
    try:
        workflow = await workflow_service.get_workflow_db(session, workflow_id, tenant_id=current_workspace_id())
        if not workflow:
            raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")
        await session.commit()
    except HTTPException:
        raise
    except Exception as e:
        await session.rollback()
        logger.warning("DB get_workflow for autolayout failed: %s", str(e)[:160])
        workflow = workflow_service.get_workflow(workflow_id)
        if not workflow:
            raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")
    finally:
        await session.close()

    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    # v3.0.1 P2（A2）：ELK 子进程改异步——事件循环不再被冻结至多 30s。
    layouted_nodes = await apply_autolayout_async(nodes, edges)

    # 保存布局后的节点位置
    workflow["nodes"] = layouted_nodes
    session = session_factory.create_session()
    try:
        await workflow_service.save_workflow_db(session, workflow, tenant_id=current_workspace_id())
        await session.commit()
    except Exception as e:
        await session.rollback()
        logger.warning("Save autolayout failed: %s", str(e)[:160])
    finally:
        await session.close()

    return {"nodes": layouted_nodes, "edges": edges}


@router.post("/generate")
async def generate_workflow(
    body: WorkflowGenerateRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.create")),
    _csrf: None = Depends(require_csrf_token),
):
    """LLM Tool Calling 模式生成工作流。

    流程：创建空白工作流(start+end) → AgentRuntime tool calling 填充节点 → 返回。
    """
    logger.info("POST /workflows/generate prompt=%s", body.prompt[:100])
    session = session_factory.create_session()
    try:
        config = await _load_model_config()

        # 1. 创建空白工作流（start + end）
        blank = workflow_service.create_blank_workflow(body.prompt)
        saved = await workflow_service.save_workflow_db(session, blank, tenant_id=current_workspace_id())
        workflow_id = saved["id"]
        await session.commit()
        logger.info("Created blank workflow: id=%s", workflow_id)

        # 2. 用 copilot tool calling 填充节点（结果经 workflow 落库，响应体不使用）
        await agent_chat_service.execute_agent_chat(
            session,
            AgentChatRequest(
                surface="workflow_copilot",
                prompt=body.prompt,
                workflowId=workflow_id,
                apply=True,
                maxSteps=8,
            ),
            model_config=config,
        )
        await session.commit()

        # 3. 返回最终工作流
        final_workflow = await workflow_service.get_workflow_db(session, workflow_id, tenant_id=current_workspace_id())
        validate_workflow_for_persistence(final_workflow)
        logger.info(
            "Workflow generated: id=%s name=%s nodes=%d edges=%d",
            final_workflow.get("id"),
            final_workflow.get("name"),
            len(final_workflow.get("nodes", [])),
            len(final_workflow.get("edges", [])),
        )
        return WorkflowGenerateWrapper(workflow=final_workflow)
    except WorkflowGateError as e:
        await session.rollback()
        logger.warning("Generate workflow blocked by gate: %s", str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        await session.rollback()
        logger.exception("Generate workflow failed")
        raise
    finally:
        await session.close()


@router.post("/{workflow_id}/copilot/edit", response_model=WorkflowCopilotEditWrapper)
async def edit_workflow_with_copilot(
    workflow_id: str,
    body: WorkflowCopilotEditRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /workflows/%s/copilot/edit prompt=%s", workflow_id, body.prompt[:100])
    config = await _load_model_config()
    session = session_factory.create_session()
    try:
        result = await agent_chat_service.execute_agent_chat(
            session,
            AgentChatRequest(
                surface="workflow_copilot",
                prompt=body.prompt,
                workflowId=workflow_id,
                conversationId=body.conversation_id,
                apply=body.apply,
                dryRun=body.dry_run,
                maxSteps=body.max_steps,
            ),
            model_config=config,
        )
        if result.status == "succeeded" and not body.dry_run:
            # edit_workflow 内部已完成 targeted autolayout 与持久化。
            await session.commit()
        else:
            await session.rollback()
        return WorkflowCopilotEditWrapper(
            result=WorkflowCopilotEditResponse(
                workflowId=result.workflow_id or workflow_id,
                conversationId=result.conversation_id,
                content=result.content,
                status=result.status,
                toolCalls=result.tool_calls,
                workflowDiff=result.workflow_diff,
                workflow=result.workflow,
                workflowPreviewId=getattr(result, "workflow_preview_id", None),
                workflowPreview=getattr(result, "workflow_preview", None),
                errors=result.errors,
            )
        )
    except (ValueError, WorkflowGateError) as e:
        await session.rollback()
        logger.warning("Copilot edit failed: %s", str(e)[:200])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        await session.rollback()
        logger.exception("Copilot edit failed")
        raise
    finally:
        await session.close()


@router.post("/{workflow_id}/copilot/preview/confirm", response_model=WorkflowPreviewConfirmResponse)
async def confirm_workflow_preview(
    workflow_id: str,
    body: WorkflowPreviewConfirmRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /workflows/%s/copilot/preview/confirm preview=%s", workflow_id, body.preview_id)
    session = session_factory.create_session()
    try:
        result = await workflow_preview_service.confirm_workflow_preview(
            session,
            workflow_id=workflow_id,
            workspace_id=current_workspace_id(),
            preview_id=body.preview_id,
            conversation_id=body.conversation_id,
            fallback_workflow=body.fallback_workflow,
            fallback_workflow_diff=body.fallback_workflow_diff,
            fallback_tool_calls=body.fallback_tool_calls,
            fallback_base_hash=body.fallback_base_hash,
        )
        await session.commit()
        finalized_preview = await workflow_preview_service.finalize_workflow_preview(
            body.preview_id,
            committed=True,
        )
        return WorkflowPreviewConfirmResponse(
            workflowId=workflow_id,
            conversationId=body.conversation_id,
            workflow=result["workflow"],
            workflowDiff=result.get("workflowDiff") or {},
            toolCalls=result.get("toolCalls") or [],
            preview=finalized_preview or result["preview"],
        )
    except workflow_preview_service.WorkflowPreviewError as e:
        await session.rollback()
        await workflow_preview_service.finalize_workflow_preview(body.preview_id, committed=False)
        logger.warning("Confirm workflow preview failed: %s", str(e)[:200])
        raise HTTPException(status_code=409, detail=str(e))
    except Exception:
        await session.rollback()
        await workflow_preview_service.finalize_workflow_preview(body.preview_id, committed=False)
        logger.exception("Confirm workflow preview failed")
        raise
    finally:
        await session.close()


@router.post("/{workflow_id}/copilot/preview/cancel", response_model=WorkflowPreviewCancelResponse)
async def cancel_workflow_preview(
    workflow_id: str,
    body: WorkflowPreviewCancelRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /workflows/%s/copilot/preview/cancel preview=%s", workflow_id, body.preview_id)
    try:
        result = await workflow_preview_service.cancel_workflow_preview(
            workflow_id=workflow_id,
            workspace_id=current_workspace_id(),
            preview_id=body.preview_id,
            conversation_id=body.conversation_id,
        )
        return WorkflowPreviewCancelResponse(
            workflowId=workflow_id,
            conversationId=body.conversation_id,
            preview=result["preview"],
        )
    except workflow_preview_service.WorkflowPreviewError as e:
        logger.warning("Cancel workflow preview failed: %s", str(e)[:200])
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{workflow_id}/copilot/abort")
async def abort_copilot(
    workflow_id: str,
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """取消正在运行的 copilot 任务（对齐 Sim abort route）。

    两阶段取消：先设置 AbortSignal 让 runtime 优雅退出，
    如果 signal 未生效则 cancel asyncio.Task。
    """
    from app.core.agent.abort import AbortManager

    manager = AbortManager.get_instance()
    result = manager.abort(workflow_id=workflow_id, reason="user_cancelled")
    logger.info("POST /workflows/%s/copilot/abort result=%s", workflow_id, result)
    return result


@router.post("/run")
async def run_workflow(
    body: WorkflowRunRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    input_text = body.input or (json.dumps(body.inputs, ensure_ascii=False, default=str) if body.inputs else "")
    logger.info("POST /workflows/run workflowId=%s inputKeys=%s", body.workflow_id, sorted(body.inputs))
    config = await _load_model_config()
    run_id = f"wfr_{uuid.uuid4().hex}"

    # V30-WP-03-2：queued 模式——写 run + 入队后返回（独立 worker 认领执行，
    # 重启不丢在途任务）；inprocess 保持既有进程内执行（应急回退口径）。
    if settings.workflow_execution_mode == "queued":
        payload = await workflow_service.enqueue_workflow_run(
            body.workflow_id,
            input_text,
            workspace_id=current_workspace_id(),
            actor_user_id=context.user.id if context.user else None,
            target_node_id=body.node_id,
            input_variables=body.inputs,
            workflow_snapshot=body.workflow_snapshot if body.node_id else None,
            pinned_step_outputs=body.pinned_step_outputs if body.node_id else None,
            run_id=run_id,
            model=(config or {}).get("model") if isinstance(config, dict) else getattr(config, "model", ""),
        )
        async with session_factory.create_session() as audit_session:
            await identity_service.append_audit_log(
                audit_session,
                workspace_id=current_workspace_id(),
                actor_id=context.user.id if context.user else None,
                action="workflow.run.enqueued",
                resource_type="workflow",
                resource_id=body.workflow_id,
                metadata={"runId": run_id, "mode": "queued"},
            )
            await audit_session.commit()
        return {
            "id": payload.get("id") or run_id,
            "workflowId": body.workflow_id,
            "status": "queued",
            "runId": run_id,
            "output": "",
            "steps": [],
            "progress": 0,
        }

    session = session_factory.create_session()
    try:
        result = await workflow_service.run_workflow(
            body.workflow_id,
            input_text,
            workspace_id=current_workspace_id(),
            model_config=config,
            session=session,
            target_node_id=body.node_id,
            workflow_snapshot=body.workflow_snapshot if body.node_id else None,
            pinned_step_outputs=body.pinned_step_outputs if body.node_id else None,
            idempotency_key=body.idempotency_key,
            actor_user_id=context.user.id if context.user else None,
            input_variables=body.inputs,
            run_id=run_id,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=current_workspace_id(),
            actor_id=context.user.id if context.user else None,
            action="workflow.run",
            resource_type="workflow",
            resource_id=body.workflow_id,
            metadata={
                "runId": result.get("id"),
                "status": result.get("status"),
                "targetNodeId": body.node_id,
            },
        )
        await session.commit()
        logger.info(
            "Workflow run done: id=%s status=%s steps=%d tokens=%d duration=%dms",
            result.get("id"),
            result.get("status"),
            len(result.get("steps", [])),
            result.get("tokens", 0),
            result.get("durationMs", 0),
        )
        return WorkflowRunWrapper(run=result)
    except asyncio.CancelledError:
        await session.rollback()
        await workflow_service.record_cancelled_workflow_run(
            session=session,
            run_id=run_id,
            workflow_id=body.workflow_id,
            workspace_id=current_workspace_id(),
            input_text=input_text,
            actor_user_id=context.user.id if context.user else None,
            reason="user_cancelled",
        )
        await session.commit()
        raise
    except WorkflowValidationError as e:
        await session.rollback()
        friendly_error = workflow_service.make_workflow_error_message(e)
        logger.warning("Run workflow validation failed: %s", friendly_error)
        raise HTTPException(status_code=400, detail=friendly_error)
    except ValueError as e:
        await session.rollback()
        friendly_error = workflow_service.make_workflow_error_message(e)
        logger.warning("Run workflow failed: %s", friendly_error)
        raise HTTPException(status_code=400, detail=friendly_error)
    except workflow_service.WorkflowConcurrencyLimitError as e:
        await session.rollback()
        logger.warning("Run workflow rejected by concurrency limit: %s", e)
        raise HTTPException(status_code=429, detail=str(e))
    except Exception as e:
        await session.rollback()
        logger.exception("Run workflow failed")
        raise HTTPException(status_code=500, detail=workflow_service.make_workflow_error_message(e))
    finally:
        await session.close()
