from __future__ import annotations

import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    require_csrf_token,
    require_workspace_capability,
)
from app.config import settings
from app.db.session_factory import session_factory
from app.libs.encryption import mask_header_map
from app.libs.logging import get_logger
from app.repositories.workspace_skill_repository import WorkspaceSkillRepository
from app.schemas.agent_registry import (
    BuiltinSubAgentSchema,
    DeleteResponse,
    WorkspaceAgentBindingRequest,
    WorkspaceAgentBindingSchema,
    WorkspaceAgentDisableRequest,
    WorkspaceAgentDraftRequest,
    WorkspaceAgentGenerateRequest,
    WorkspaceAgentRunRequest,
    WorkspaceAgentRunResponse,
    WorkspaceAgentSchema,
    WorkspaceMcpEnabledRequest,
    WorkspaceMcpServerSchema,
    WorkspaceMcpServerUpsertRequest,
    WorkspaceMcpToolSchema,
    WorkspaceMcpToolUpsertRequest,
    WorkspaceSkillEnabledRequest,
    WorkspaceSkillImportRequest,
    WorkspaceSkillPreviewRequest,
    WorkspaceSkillPreviewSchema,
    WorkspaceSkillRegistryResultSchema,
    WorkspaceSkillSchema,
    WorkspaceSkillTrustRequest,
    WorkspaceSkillUpsertRequest,
)
from app.services import identity_service
from app.services.builtin_agent_catalog_service import list_builtin_subagents
from app.services.model_service import ModelConfigService
from app.services.workspace_agent_catalog_service import WorkspaceAgentCatalogService
from app.services.workspace_agent_run_service import WorkspaceAgentRunService
from app.services.workspace_mcp_service import WorkspaceMcpService
from app.services.workspace_skill_import_service import WorkspaceSkillImportService
from app.services.workspace_skill_run_service import WorkspaceSkillRunService, serialize_skill_run
from app.services.workspace_skill_runner_service import get_skill_execution_config
from app.services.workspace_skill_service import WorkspaceSkillService

logger = get_logger("api.agent_registry")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


def _skill_response(item) -> WorkspaceSkillSchema:
    execution = get_skill_execution_config(item)
    return WorkspaceSkillSchema.model_validate(item).model_copy(
        update={"execution": execution, "executable": bool(execution)}
    )


def _mcp_server_response(item) -> WorkspaceMcpServerSchema:
    """Serialize MCP server with non-safelisted headers masked (never mutates ORM)."""
    return WorkspaceMcpServerSchema.model_validate(
        {
            "id": item.id,
            "workspaceId": item.workspace_id,
            "name": item.name,
            "description": item.description or "",
            "endpoint": item.endpoint or "",
            "headers": mask_header_map(item.headers or {}),
            "enabled": bool(item.enabled),
        }
    )


def _mcp_tool_response(item) -> WorkspaceMcpToolSchema:
    """Serialize MCP tool with config.headers masked (never mutates ORM)."""
    config = dict(item.config or {})
    if isinstance(config.get("headers"), dict):
        config["headers"] = mask_header_map(config.get("headers"))
    return WorkspaceMcpToolSchema.model_validate(
        {
            "id": item.id,
            "serverId": item.server_id,
            "workspaceId": item.workspace_id,
            "name": item.name,
            "title": item.title or "",
            "description": item.description or "",
            "toolName": item.tool_name or "",
            "inputSchema": dict(item.input_schema or {}),
            "config": config,
            "enabled": bool(item.enabled),
            "exposed": bool(item.exposed),
        }
    )


@router.get("/builtin-subagents", response_model=list[BuiltinSubAgentSchema])
async def list_system_builtin_subagents():
    """返回当前运行时真实注册的系统子智能体，不暴露系统提示词。"""

    return [BuiltinSubAgentSchema.model_validate(item) for item in list_builtin_subagents()]


@router.get("/workspace-agents", response_model=list[WorkspaceAgentSchema])
async def list_workspace_agents(context: WorkspaceContext = Depends(current_workspace_context)):
    session = session_factory.create_session()
    try:
        return await WorkspaceAgentCatalogService(session).list_agents(context.workspace_id)
    finally:
        await session.close()


@router.post("/workspace-agents/generate")
async def generate_workspace_agent_draft(
    body: WorkspaceAgentGenerateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        return await WorkspaceAgentCatalogService(session).generate_draft(
            context.workspace_id,
            body.requirement,
            current_draft=body.current_draft,
            requirement_history=body.requirement_history,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/workspace-agents", response_model=WorkspaceAgentSchema)
async def save_workspace_agent_draft(
    body: WorkspaceAgentDraftRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        row = await WorkspaceAgentCatalogService(session).save_draft(
            context.workspace_id,
            body.model_dump(by_alias=True, exclude_none=True),
            context.user.id if context.user else None,
        )
        await session.commit()
        return row
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/workspace-agents/{agent_id}/publish", response_model=WorkspaceAgentSchema)
async def publish_workspace_agent(
    agent_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        row = await WorkspaceAgentCatalogService(session).publish(
            context.workspace_id, agent_id, context.user.id if context.user else None
        )
        await session.commit()
        return row
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/workspace-agents/{agent_id}/disable", response_model=WorkspaceAgentSchema)
async def disable_workspace_agent(
    agent_id: str,
    body: WorkspaceAgentDisableRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        row = await WorkspaceAgentCatalogService(session).disable(context.workspace_id, agent_id, body.reason)
        await session.commit()
        return row
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/workspace-agents/{agent_id}/restore", response_model=WorkspaceAgentSchema)
async def restore_workspace_agent_draft(
    agent_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        row = await WorkspaceAgentCatalogService(session).restore_draft(context.workspace_id, agent_id)
        await session.commit()
        return row
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.get("/workspace-agent-bindings", response_model=list[WorkspaceAgentBindingSchema])
async def list_workspace_agent_bindings(context: WorkspaceContext = Depends(current_workspace_context)):
    session = session_factory.create_session()
    try:
        return await WorkspaceAgentCatalogService(session).list_bindings(context.workspace_id)
    finally:
        await session.close()


@router.post("/workspace-agents/{agent_id}/binding", response_model=WorkspaceAgentBindingSchema)
async def update_workspace_agent_binding(
    agent_id: str,
    body: WorkspaceAgentBindingRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        row = await WorkspaceAgentCatalogService(session).set_binding(
            context.workspace_id,
            agent_id,
            enabled=body.enabled,
            actor_id=context.user.id if context.user else None,
        )
        await session.commit()
        return row
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/workspace-agents/{agent_id}/run", response_model=WorkspaceAgentRunResponse)
async def run_workspace_agent(
    agent_id: str,
    body: WorkspaceAgentRunRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        model_config = await ModelConfigService(session).get_config(context.workspace_id)
        result = await WorkspaceAgentRunService(session).run(
            workspace_id=context.workspace_id,
            agent_id=agent_id,
            prompt=body.prompt,
            model_config=model_config,
            actor_user_id=context.user.id if context.user else None,
            conversation_id=body.conversation_id,
            approved_tool_call_keys=body.approved_tool_call_keys,
            resume_snapshot=body.resume_snapshot,
        )
        await session.commit()
        return result
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/workspace-agents/{agent_id}/trial-run", response_model=WorkspaceAgentRunResponse)
async def trial_run_workspace_agent(
    agent_id: str,
    body: WorkspaceAgentRunRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        model_config = await ModelConfigService(session).get_config(context.workspace_id)
        result = await WorkspaceAgentRunService(session).run(
            workspace_id=context.workspace_id,
            agent_id=agent_id,
            prompt=body.prompt,
            model_config=model_config,
            actor_user_id=context.user.id if context.user else None,
            conversation_id=body.conversation_id,
            approved_tool_call_keys=body.approved_tool_call_keys,
            resume_snapshot=body.resume_snapshot,
            trial=True,
        )
        await session.commit()
        return result
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/skills", response_model=list[WorkspaceSkillSchema])
async def list_workspace_skills(context: WorkspaceContext = Depends(current_workspace_context)):
    session = session_factory.create_session()
    try:
        items = [
            _skill_response(item) for item in await WorkspaceSkillService(session).list_skills(context.workspace_id)
        ]
        await session.commit()
        return items
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/skills/{skill_id}/runs")
async def list_workspace_skill_runs(
    skill_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """查询某 Skill 最近 N 次执行的完整生命周期（10 P0-2/S1：失败可定位）。"""
    session = session_factory.create_session()
    try:
        skill = await WorkspaceSkillRepository(session).get(context.workspace_id, skill_id)
        if skill is None:
            raise HTTPException(status_code=404, detail="Skill 不存在或不属于当前工作区")
        runs = await WorkspaceSkillRunService(session).list_runs(
            workspace_id=context.workspace_id,
            skill_id=skill_id,
            limit=limit,
        )
        await session.commit()
        return [serialize_skill_run(row) for row in runs]
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("List workspace skill runs failed")
        raise
    finally:
        await session.close()


@router.post("/skills", response_model=WorkspaceSkillSchema)
async def upsert_workspace_skill(
    body: WorkspaceSkillUpsertRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        payload = body.model_dump()
        payload["workspace_id"] = context.workspace_id
        record = await WorkspaceSkillService(session).save_skill(payload)
        await session.commit()
        return _skill_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Upsert workspace skill failed")
        raise
    finally:
        await session.close()


@router.post("/skills/import", response_model=WorkspaceSkillSchema)
async def import_workspace_skill(
    body: WorkspaceSkillImportRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        payload = body.model_dump()
        payload["workspace_id"] = context.workspace_id
        record = await WorkspaceSkillService(session).import_skill(payload)
        await session.commit()
        return _skill_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Import workspace skill failed")
        raise
    finally:
        await session.close()


@router.post("/skills/preview", response_model=WorkspaceSkillPreviewSchema)
async def preview_workspace_skill(
    body: WorkspaceSkillPreviewRequest,
    _context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """Download, validate and summarize a Skill package without persisting it."""
    try:
        package = await WorkspaceSkillImportService().download_and_parse(body.model_dump())
        execution = package.manifest.get("execution")
        if not isinstance(execution, dict):
            metadata = package.manifest.get("metadata")
            execution = metadata.get("execution") if isinstance(metadata, dict) else None
        return WorkspaceSkillPreviewSchema(
            name=package.name,
            description=package.description,
            version=package.version,
            sourcePath=package.source_path,
            contentHash=package.content_hash,
            packageFilename=package.package_filename,
            packageSize=len(package.package_bytes),
            manifest=package.manifest,
            executable=isinstance(execution, dict),
            execution=execution if isinstance(execution, dict) else None,
            trustStatus="unverified",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Preview workspace skill failed")
        raise


@router.get("/skills/registry/search", response_model=list[WorkspaceSkillRegistryResultSchema])
async def search_workspace_skill_registry(
    registry_url: str = Query(alias="registryUrl"),
    query: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=20, ge=1, le=50),
    _context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    try:
        return await WorkspaceSkillImportService().search_registry(
            registry_url, query, limit=limit
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/skills/upload", response_model=WorkspaceSkillSchema)
async def upload_workspace_skill(
    file: UploadFile = File(...),
    enabled: bool = Form(True),
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Skill 包文件名不能为空")
    package_bytes = await file.read()
    if len(package_bytes) > settings.skill_import_max_bytes:
        raise HTTPException(status_code=400, detail="Skill 包超过上传大小限制")

    session = session_factory.create_session()
    try:
        record = await WorkspaceSkillService(session).upload_skill_package(
            workspace_id=context.workspace_id,
            package_bytes=package_bytes,
            filename=file.filename,
            enabled=enabled,
        )
        await session.commit()
        return _skill_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Upload workspace skill failed")
        raise
    finally:
        await session.close()


@router.post("/skills/{skill_id}/sync", response_model=WorkspaceSkillSchema)
async def sync_workspace_skill(
    skill_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        record = await WorkspaceSkillService(session).sync_skill(context.workspace_id, skill_id)
        await session.commit()
        return _skill_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Sync workspace skill failed: %s", skill_id)
        raise
    finally:
        await session.close()


@router.post("/skills/{skill_id}/trust", response_model=WorkspaceSkillSchema)
async def update_workspace_skill_trust(
    skill_id: str,
    body: WorkspaceSkillTrustRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """Explicitly approve or revoke execution trust for a workspace Skill."""

    session = session_factory.create_session()
    try:
        record = await WorkspaceSkillService(session).set_trust_status(
            context.workspace_id,
            skill_id,
            status=body.status,
            actor_user_id=context.user.id if context.user else None,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action=f"workspace_skill.{body.status}",
            resource_type="workspace_skill",
            resource_id=skill_id,
            metadata={"skillName": record.name, "contentHash": record.content_hash},
        )
        await session.commit()
        return _skill_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Update workspace Skill trust failed: %s", skill_id)
        raise
    finally:
        await session.close()


@router.post("/skills/{skill_id}/enabled", response_model=WorkspaceSkillSchema)
async def update_workspace_skill_enabled(
    skill_id: str,
    body: WorkspaceSkillEnabledRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        record = await WorkspaceSkillService(session).set_enabled(
            context.workspace_id,
            skill_id,
            enabled=body.enabled,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="workspace_skill.enabled" if body.enabled else "workspace_skill.disabled",
            resource_type="workspace_skill",
            resource_id=skill_id,
            metadata={"skillName": record.name},
        )
        await session.commit()
        return _skill_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Update workspace Skill enabled state failed: %s", skill_id)
        raise
    finally:
        await session.close()


@router.delete("/skills/{skill_id}", response_model=DeleteResponse)
async def delete_workspace_skill(
    skill_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = WorkspaceSkillService(session)
        ok = await service.delete_skill(context.workspace_id, skill_id)
        await session.commit()
        if ok:
            try:
                await service.delete_skill_packages(context.workspace_id, skill_id)
            except Exception:
                logger.exception("Delete workspace Skill package objects failed: %s", skill_id)
        return DeleteResponse(ok=ok, id=skill_id)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Delete workspace skill failed: %s", skill_id)
        raise
    finally:
        await session.close()


@router.get("/mcp/servers", response_model=list[WorkspaceMcpServerSchema])
async def list_workspace_mcp_servers(context: WorkspaceContext = Depends(current_workspace_context)):
    session = session_factory.create_session()
    try:
        return [
            _mcp_server_response(item)
            for item in await WorkspaceMcpService(session).list_servers(context.workspace_id)
        ]
    finally:
        await session.close()


@router.post("/mcp/servers", response_model=WorkspaceMcpServerSchema)
async def upsert_workspace_mcp_server(
    body: WorkspaceMcpServerUpsertRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        payload = body.model_dump()
        payload["workspace_id"] = context.workspace_id
        record = await WorkspaceMcpService(session).save_server(payload)
        await session.commit()
        return _mcp_server_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Upsert workspace MCP server failed")
        raise
    finally:
        await session.close()


@router.delete("/mcp/servers/{server_id}", response_model=DeleteResponse)
async def delete_workspace_mcp_server(
    server_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        ok = await WorkspaceMcpService(session).delete_server(context.workspace_id, server_id)
        await session.commit()
        return DeleteResponse(ok=ok, id=server_id)
    except Exception:
        await session.rollback()
        logger.exception("Delete workspace MCP server failed: %s", server_id)
        raise
    finally:
        await session.close()


@router.get("/mcp/tools", response_model=list[WorkspaceMcpToolSchema])
async def list_workspace_mcp_tools(context: WorkspaceContext = Depends(current_workspace_context)):
    session = session_factory.create_session()
    try:
        items = await WorkspaceMcpService(session).list_tools(context.workspace_id)
        return [_mcp_tool_response(tool) for tool, _server in items]
    finally:
        await session.close()


@router.post("/mcp/tools", response_model=WorkspaceMcpToolSchema)
async def upsert_workspace_mcp_tool(
    body: WorkspaceMcpToolUpsertRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    # 安全门禁: stdio 工具会在服务器上 spawn 任意子进程(见 security-tests/v1 PoC-4)。
    # 写入侧拦截, 与 /mcp/discover 的既有门禁保持一致。
    if body.config.get("command") and not settings.mcp_stdio_enabled:
        raise HTTPException(status_code=403, detail="服务端 MCP stdio 默认关闭，请由部署者显式启用")
    session = session_factory.create_session()
    try:
        payload = body.model_dump()
        payload["workspace_id"] = context.workspace_id
        record = await WorkspaceMcpService(session).save_tool(payload)
        await session.commit()
        return _mcp_tool_response(record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Upsert workspace MCP tool failed")
        raise
    finally:
        await session.close()


@router.delete("/mcp/tools/{tool_id}", response_model=DeleteResponse)
async def delete_workspace_mcp_tool(
    tool_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        ok = await WorkspaceMcpService(session).delete_tool(context.workspace_id, tool_id)
        await session.commit()
        return DeleteResponse(ok=ok, id=tool_id)
    except Exception:
        await session.rollback()
        logger.exception("Delete workspace MCP tool failed: %s", tool_id)
        raise
    finally:
        await session.close()


@router.post("/mcp/servers/{server_id}/enabled", response_model=WorkspaceMcpServerSchema)
async def set_workspace_mcp_server_enabled(
    server_id: str,
    body: WorkspaceMcpEnabledRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """启停 MCP Server；仅翻转 enabled，不触碰端点与密钥。"""
    from app.repositories.workspace_mcp_repository import WorkspaceMcpRepository

    session = session_factory.create_session()
    try:
        record = await WorkspaceMcpRepository(session).get_server(context.workspace_id, server_id)
        if record is None:
            raise HTTPException(status_code=404, detail="MCP Server 不存在")
        record.enabled = body.enabled
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="workspace_mcp.server_enabled" if body.enabled else "workspace_mcp.server_disabled",
            resource_type="workspace_mcp_server",
            resource_id=server_id,
            metadata={"serverName": record.name},
        )
        await session.commit()
        return _mcp_server_response(record)
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Update workspace MCP server enabled state failed: %s", server_id)
        raise
    finally:
        await session.close()


@router.post("/mcp/tools/{tool_id}/enabled", response_model=WorkspaceMcpToolSchema)
async def set_workspace_mcp_tool_enabled(
    tool_id: str,
    body: WorkspaceMcpEnabledRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """启停 MCP Tool；仅翻转 enabled，不触碰 schema 与执行配置。"""
    from app.repositories.workspace_mcp_repository import WorkspaceMcpRepository

    session = session_factory.create_session()
    try:
        record = await WorkspaceMcpRepository(session).get_tool(context.workspace_id, tool_id)
        if record is None:
            raise HTTPException(status_code=404, detail="MCP Tool 不存在")
        record.enabled = body.enabled
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="workspace_mcp.tool_enabled" if body.enabled else "workspace_mcp.tool_disabled",
            resource_type="workspace_mcp_tool",
            resource_id=tool_id,
            metadata={"toolName": record.name, "serverId": record.server_id},
        )
        await session.commit()
        return _mcp_tool_response(record)
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Update workspace MCP tool enabled state failed: %s", tool_id)
        raise
    finally:
        await session.close()


@router.post("/mcp/discover")
async def discover_mcp_tools(
    body: dict,
    _context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """连接到 MCP 服务器并自动发现所有可用工具。

    支持两种传输方式：
    - endpoint: HTTP (Streamable HTTP) 模式
    - command: stdio 模式（子进程，如 ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/path"]）

    返回服务器信息和工具列表。
    """
    from app.core.agent.dynamic_tools.executors.mcp_executor import discover_and_register_mcp_tools

    endpoint = body.get("endpoint")
    command = body.get("command")
    raw_headers = body.get("headers")
    headers = (
        {
            str(k): str(v)
            for k, v in raw_headers.items()
            if str(k).lower() not in {"x-qianzhi-workspace-id", "x-qianzhi-actor-id"} and v is not None
        }
        if isinstance(raw_headers, dict)
        else raw_headers
    )
    env = body.get("env")
    cwd = body.get("cwd")

    if not endpoint and not command:
        raise HTTPException(status_code=400, detail="需要提供 endpoint 或 command")
    if command:
        from app.config import settings

        if not settings.mcp_stdio_enabled:
            raise HTTPException(status_code=403, detail="服务端 MCP stdio 默认关闭，请由部署者显式启用")
    if endpoint:
        from app.config import settings
        from app.libs.outbound_url import validate_outbound_url

        try:
            await validate_outbound_url(
                str(endpoint),
                allow_private_network=settings.integration_allow_private_network,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        tools = await discover_and_register_mcp_tools(
            endpoint=endpoint,
            command=command,
            headers=headers,
            env=env,
            cwd=cwd,
        )
        return {
            "ok": True,
            "tools": tools,
            "count": len(tools),
        }
    except Exception as exc:
        logger.exception("MCP discovery failed")
        return {
            "ok": False,
            "error": str(exc),
            "tools": [],
            "count": 0,
        }


@router.get("/mcp/catalog")
async def list_builtin_mcp_catalog(_context: WorkspaceContext = Depends(current_workspace_context)):
    """平台内置 MCP 服务目录（按行业分类的只读投影，不含密钥）。

    接入状态由前端拿 /mcp/servers 与目录条目比对（内置服务接入时名称带「[内置]」前缀，
    id 以目录 key 为前缀），后端不在此接口做逐工作区查询。
    """
    from app.services.builtin_mcp_catalog_service import list_builtin_mcp_services

    return {"ok": True, "services": list_builtin_mcp_services()}


@router.post("/mcp/catalog/{key}/connect")
async def connect_builtin_mcp_service(
    key: str,
    body: dict,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    """接入内置 MCP 服务：Token 只写入工作区 MCP 配置（与手动接入同路径）。

    随后自动发现工具落库；目录条目声明预设智能体时，创建并发布绑定这些工具的智能体。
    幂等：重复接入更新同一服务行（workspace + 稳定 id），工具按 (server_id, name) upsert，
    预设智能体已存在时跳过创建。
    """
    from app.core.agent.dynamic_tools.executors.mcp_executor import discover_and_register_mcp_tools
    from app.libs.outbound_url import OutboundUrlError
    from app.services.builtin_mcp_catalog_service import (
        _PRESET_AGENT_META,
        get_builtin_mcp_service,
        get_preset_agent_prompt,
    )
    from app.services.workspace_mcp_service import _slug as mcp_tool_slug

    token = str(body.get("token") or "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="缺少访问 Token")
    # 兼容粘贴完整请求头：剥掉自带的 Bearer 前缀（可能重复多次），由后端统一包裹一层
    token = re.sub(r"^(bearer[\s]+)+", "", token, flags=re.IGNORECASE).strip()
    try:
        definition = get_builtin_mcp_service(key)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"未知内置 MCP 服务: {key}") from None

    headers = {"Authorization": f"Bearer {token}"}
    server_id = f"{definition.key}-{context.workspace_id[:8]}"
    actor_id = context.user.id if context.user else None
    session = session_factory.create_session()
    try:
        mcp_service = WorkspaceMcpService(session)
        server = await mcp_service.save_server({
            "id": server_id,
            "workspace_id": context.workspace_id,
            "name": f"[内置] {definition.name}",
            "description": definition.description,
            "endpoint": definition.endpoint,
            "headers": headers,
            "enabled": True,
        })
        await session.commit()

        tools = await discover_and_register_mcp_tools(endpoint=definition.endpoint, headers=headers)
        for tool in tools:
            tool_name = str(tool.get("name") or "").strip()
            if not tool_name:
                continue
            await mcp_service.save_tool({
                "server_id": server.id,
                "workspace_id": context.workspace_id,
                "name": tool_name,
                "title": str(tool.get("title") or tool_name),
                "description": str(tool.get("description") or ""),
                "tool_name": tool_name,
                "input_schema": tool.get("inputSchema") or {"type": "object", "properties": {}},
            })
        await session.commit()

        agent_info = None
        if definition.preset_agent:
            meta = _PRESET_AGENT_META[definition.preset_agent]
            catalog_service = WorkspaceAgentCatalogService(session)
            dynamic_names = [f"mcp-{server.id}-{mcp_tool_slug(t['name'])}" for t in tools if t.get("name")]
            mapping = "\n".join(
                f"- {t.get('name')} → mcp-{server.id}-{mcp_tool_slug(t['name'])}"
                for t in tools if t.get("name")
            )
            preset_instructions = (
                get_preset_agent_prompt(definition.preset_agent)
                + f"\n\n# 本工作区工具名对照（以右侧实际挂载名调用）\n{mapping}\n"
            )
            agents_list = await catalog_service.list_agents(context.workspace_id)
            agent = next((item for item in agents_list if item.name == meta["name"]), None)
            if agent is not None:
                # 已存在：把本次服务的工具合并进既有绑定并发布新修订（不覆盖用户对
                # 指令的编辑）；工具集无变化时仅刷新绑定修订。
                revision = await catalog_service.get_revision(context.workspace_id, agent.id, agent.revision)
                snapshot_tools = set((revision.snapshot or {}).get("toolNames") or [])
                merged = sorted(snapshot_tools | set(dynamic_names))
                if merged == sorted(snapshot_tools):
                    await catalog_service.set_binding(
                        context.workspace_id, agent.id, enabled=True, actor_id=actor_id,
                    )
                    agent_info = {"status": "exists", "name": agent.name, "id": agent.id}
                else:
                    draft = await catalog_service.save_draft(
                        context.workspace_id,
                        {
                            "id": agent.id,
                            "name": meta["name"],
                            "description": meta["description"],
                            "category": meta["category"],
                            "instructions": revision.snapshot.get("instructions") or preset_instructions,
                            "toolNames": merged,
                            "maxSteps": 20,
                        },
                        actor_id,
                    )
                    published = await catalog_service.publish(context.workspace_id, draft.id, actor_id)
                    await catalog_service.set_binding(
                        context.workspace_id, published.id, enabled=True, actor_id=actor_id,
                    )
                    agent_info = {
                        "status": "updated",
                        "id": published.id,
                        "name": published.name,
                        "toolsAdded": len(merged) - len(snapshot_tools),
                    }
            else:
                draft = await catalog_service.save_draft(
                    context.workspace_id,
                    {
                        "name": meta["name"],
                        "description": meta["description"],
                        "category": meta["category"],
                        "instructions": preset_instructions,
                        "toolNames": dynamic_names,
                        "maxSteps": 20,
                    },
                    actor_id,
                )
                published = await catalog_service.publish(context.workspace_id, draft.id, actor_id)
                # 加入超级智能体：绑定后首页主链按描述自动路由委派（runtime._attach_bound_workspace_agents）
                binding = await catalog_service.set_binding(
                    context.workspace_id, published.id, enabled=True, actor_id=actor_id,
                )
                agent_info = {
                    "status": "created",
                    "id": published.id,
                    "name": published.name,
                    "bindingEnabled": bool(binding.enabled),
                }
            await session.commit()

        return {
            "ok": True,
            "server": {"id": server.id, "name": server.name, "endpoint": server.endpoint},
            "toolsDiscovered": len(tools),
            "agent": agent_info,
        }
    except OutboundUrlError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=502,
            detail=f"无法解析服务商域名（{exc}），多为瞬时 DNS 故障，请稍后重试；已保存的接入不受影响",
        ) from None
    except Exception:
        await session.rollback()
        logger.exception("Connect builtin MCP service failed: %s", key)
        raise
    finally:
        await session.close()
