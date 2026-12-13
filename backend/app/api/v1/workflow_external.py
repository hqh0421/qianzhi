from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.session_factory import close_session_safely, rollback_session_safely, session_factory
from app.libs.logging import get_logger
from app.models.workflow_tool import WorkflowTool
from app.services.identity_service import append_audit_log
from app.services.workflow_tool_api_key_service import WorkflowToolApiKeyService
from app.services.workflow_tool_service import WorkflowToolService

router = APIRouter()
logger = get_logger("api.workflow_external")


class ExternalWorkflowRunRequest(BaseModel):
    inputs: dict = Field(default_factory=dict)


def _api_key(authorization: str | None, x_api_key: str | None) -> str:
    if x_api_key:
        return x_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def _safe_headers(request: Request) -> dict[str, str]:
    sensitive = {"authorization", "x-api-key", "cookie", "set-cookie"}
    return {
        name: ("[REDACTED]" if name.lower() in sensitive else value)
        for name, value in request.headers.items()
    }


def _key_reference(raw_key: str) -> str:
    return f"{raw_key[:14]}..." if raw_key else "missing"


def _has_webhook_entry(snapshot: dict) -> bool:
    return any(
        isinstance(node, dict) and node.get("type") == "webhook"
        for node in snapshot.get("nodes", [])
    )


def _map_webhook_inputs(payload: dict, schema: dict, request: Request) -> dict:
    properties = schema.get("properties") or {}
    mapped = {name: payload[name] for name in properties if name in payload}
    context_values = {
        "body": payload,
        "query": dict(request.query_params),
        "headers": _safe_headers(request),
        "method": request.method,
    }
    for name, value in context_values.items():
        if name in properties:
            mapped[name] = value
    return mapped


@router.post("/workflow-apps/{workflow_app_id}/webhook")
async def trigger_external_workflow_webhook(
    workflow_app_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
):
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook 请求体必须是 JSON 对象") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook 请求体必须是 JSON 对象")
    request.state.webhook_payload = payload
    request.state.invocation_source = "webhook"
    request.state.audit_action = "workflow.app_webhook_called"
    return await run_external_workflow_tool(
        workflow_app_id,
        ExternalWorkflowRunRequest(inputs=payload),
        request,
        authorization,
        x_api_key,
    )


@router.post("/workflow-apps/{workflow_app_id}/run")
@router.post("/workflow-tools/{workflow_app_id}/run", deprecated=True)
async def run_external_workflow_tool(
    workflow_app_id: str,
    body: ExternalWorkflowRunRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
):
    request_id = f"wfa_req_{uuid.uuid4().hex}"
    raw_key = _api_key(authorization, x_api_key)
    logger.info(
        "External workflow request received: request_id=%s method=%s path=%s client=%s "
        "workflow_app_id=%s api_key=%s headers=%s body=%s",
        request_id,
        request.method,
        request.url.path,
        request.client.host if request.client else "unknown",
        workflow_app_id,
        _key_reference(raw_key),
        json.dumps(_safe_headers(request), ensure_ascii=False, sort_keys=True),
        json.dumps({"inputs": body.inputs}, ensure_ascii=False, default=str),
    )
    if not raw_key:
        logger.warning("External workflow request rejected: request_id=%s reason=missing_api_key", request_id)
        raise HTTPException(status_code=401, detail="缺少服务 API Key")
    session = session_factory.create_session()
    try:
        resolved = await WorkflowToolApiKeyService(session).resolve(raw_key, workflow_app_id)
        if resolved is None:
            logger.warning(
                "External workflow request rejected: request_id=%s workflow_app_id=%s "
                "reason=invalid_api_key_or_unavailable",
                request_id,
                workflow_app_id,
            )
            raise HTTPException(status_code=401, detail="服务 API Key 无效、已撤销或工具不可用")
        _, resolved_tool = resolved
        tool = await session.scalar(
            select(WorkflowTool)
            .options(selectinload(WorkflowTool.revisions))
            .where(WorkflowTool.id == resolved_tool.id)
        )
        if tool is None:
            raise HTTPException(status_code=404, detail="工作流工具不存在")
        invocation_source = getattr(request.state, "invocation_source", "external_api")
        if invocation_source == "webhook":
            active_revision = next(
                (revision for revision in tool.revisions if revision.id == tool.active_revision_id),
                None,
            )
            if active_revision is None or not _has_webhook_entry(active_revision.workflow_snapshot):
                raise HTTPException(status_code=409, detail="当前发布版本没有 Webhook 入口节点")
            body.inputs = _map_webhook_inputs(
                getattr(request.state, "webhook_payload", body.inputs),
                active_revision.input_schema,
                request,
            )

        workspace_id, app_id = tool.workspace_id, tool.id
        api_key_id, revision_id = resolved[0].id, tool.active_revision_id
        admitted_run_id = None

        async def commit_webhook_admission(run_id: str) -> None:
            nonlocal admitted_run_id
            # API-key use, admission and this audit entry commit together before any wait.
            await append_audit_log(
                session,
                workspace_id=tool.workspace_id,
                actor_id=None,
                action="workflow.app_webhook_queued",
                resource_type="workflow_app",
                resource_id=tool.id,
                metadata={"apiKeyId": resolved[0].id, "revisionId": tool.active_revision_id, "runId": run_id},
            )
            await session.commit()
            admitted_run_id = run_id

        definition = WorkflowToolService(session).build_tool_definition(
            tool,
            queue_surface="webhook" if invocation_source == "webhook" else None,
            commit_admission=commit_webhook_admission if invocation_source == "webhook" else None,
        )
        try:
            payload = definition.input_model.model_validate(body.inputs).model_dump()
        except ValidationError as exc:
            logger.warning(
                "External workflow input validation failed: request_id=%s workflow_app_id=%s errors=%s",
                request_id,
                workflow_app_id,
                json.dumps(exc.errors(), ensure_ascii=False, default=str),
            )
            raise HTTPException(status_code=422, detail="请求 inputs 不符合已发布的输入契约") from exc
        logger.info(
            "External workflow execution starting: request_id=%s workflow_app_id=%s revision_id=%s payload=%s",
            request_id,
            workflow_app_id,
            tool.active_revision_id,
            json.dumps(payload, ensure_ascii=False, default=str),
        )
        payload["__invocation_source"] = invocation_source
        result = await definition.executor(payload, session)
        try:
            await append_audit_log(
                session,
                workspace_id=workspace_id,
                actor_id=None,
                action=getattr(request.state, "audit_action", "workflow.app_external_called"),
                resource_type="workflow_app",
                resource_id=app_id,
                metadata={
                    "workflowAppId": app_id,
                    "apiKeyId": api_key_id,
                    "revisionId": revision_id,
                    "ok": result.ok,
                    "status": result.data.get("status") if result.data else None,
                    "runId": result.data.get("runId") if result.data else None,
                },
            )
            await session.commit()
        except Exception:
            if not admitted_run_id:
                raise
            # The admission audit is durable. A follow-up failure must not invite a duplicate POST.
            logger.exception("Webhook outcome audit unavailable: run_id=%s", admitted_run_id)
            await rollback_session_safely(session)
        if invocation_source == "webhook" and result.data and result.data.get("pending"):
            return JSONResponse(
                status_code=202, content=jsonable_encoder(result.data), media_type="application/json; charset=utf-8"
            )
        if not result.ok:
            logger.warning(
                "External workflow execution failed: request_id=%s workflow_app_id=%s summary=%s data=%s",
                request_id,
                workflow_app_id,
                result.summary,
                json.dumps(result.data, ensure_ascii=False, default=str),
            )
            raise HTTPException(status_code=422, detail=result.summary)
        logger.info(
            "External workflow execution completed: request_id=%s workflow_app_id=%s run_id=%s result=%s",
            request_id,
            workflow_app_id,
            result.data.get("runId") if result.data else None,
            json.dumps(result.data, ensure_ascii=False, default=str),
        )
        # Windows PowerShell 5.1 may decode ``application/json`` as the active
        # ANSI code page when no charset is declared, producing mojibake for
        # otherwise valid UTF-8 JSON. Keep the bytes and the declared encoding
        # unambiguous for external integrations.
        return JSONResponse(
            content=jsonable_encoder(result.data),
            media_type="application/json; charset=utf-8",
        )
    except HTTPException as exc:
        await session.rollback()
        logger.warning(
            "External workflow request completed with error: request_id=%s workflow_app_id=%s status=%s detail=%s",
            request_id,
            workflow_app_id,
            exc.status_code,
            exc.detail,
        )
        raise
    except Exception as exc:
        await session.rollback()
        logger.exception(
            "External workflow request crashed: request_id=%s workflow_app_id=%s error_type=%s error=%s inputs=%s",
            request_id,
            workflow_app_id,
            type(exc).__name__,
            str(exc),
            json.dumps(body.inputs, ensure_ascii=False, default=str),
        )
        raise HTTPException(
            status_code=500,
            detail={
                "message": "外部工作流执行失败",
                "requestId": request_id,
            },
        ) from exc
    finally:
        await close_session_safely(session)
