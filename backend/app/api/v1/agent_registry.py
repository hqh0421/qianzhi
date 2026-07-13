from __future__ import annotations

from fastapi import APIRouter, Query

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.agent_registry import (
    DeleteResponse,
    WorkspaceMcpServerSchema,
    WorkspaceMcpServerUpsertRequest,
    WorkspaceMcpToolSchema,
    WorkspaceMcpToolUpsertRequest,
    WorkspaceSkillSchema,
    WorkspaceSkillUpsertRequest,
)
from app.services.workspace_mcp_service import WorkspaceMcpService
from app.services.workspace_skill_service import WorkspaceSkillService

logger = get_logger("api.agent_registry")
router = APIRouter()


@router.get("/skills", response_model=list[WorkspaceSkillSchema])
async def list_workspace_skills(workspace_id: str = Query(..., alias="workspaceId")):
    session = session_factory.create_session()
    try:
        return [
            WorkspaceSkillSchema.model_validate(item)
            for item in await WorkspaceSkillService(session).list_skills(workspace_id)
        ]
    finally:
        await session.close()


@router.post("/skills", response_model=WorkspaceSkillSchema)
async def upsert_workspace_skill(body: WorkspaceSkillUpsertRequest):
    session = session_factory.create_session()
    try:
        record = await WorkspaceSkillService(session).save_skill(body.model_dump())
        await session.commit()
        return WorkspaceSkillSchema.model_validate(record)
    except Exception:
        await session.rollback()
        logger.exception("Upsert workspace skill failed")
        raise
    finally:
        await session.close()


@router.delete("/skills/{skill_id}", response_model=DeleteResponse)
async def delete_workspace_skill(skill_id: str, workspace_id: str = Query(..., alias="workspaceId")):
    session = session_factory.create_session()
    try:
        ok = await WorkspaceSkillService(session).delete_skill(workspace_id, skill_id)
        await session.commit()
        return DeleteResponse(ok=ok, id=skill_id)
    except Exception:
        await session.rollback()
        logger.exception("Delete workspace skill failed: %s", skill_id)
        raise
    finally:
        await session.close()


@router.get("/mcp/servers", response_model=list[WorkspaceMcpServerSchema])
async def list_workspace_mcp_servers(workspace_id: str = Query(..., alias="workspaceId")):
    session = session_factory.create_session()
    try:
        return [
            WorkspaceMcpServerSchema.model_validate(item)
            for item in await WorkspaceMcpService(session).list_servers(workspace_id)
        ]
    finally:
        await session.close()


@router.post("/mcp/servers", response_model=WorkspaceMcpServerSchema)
async def upsert_workspace_mcp_server(body: WorkspaceMcpServerUpsertRequest):
    session = session_factory.create_session()
    try:
        record = await WorkspaceMcpService(session).save_server(body.model_dump())
        await session.commit()
        return WorkspaceMcpServerSchema.model_validate(record)
    except Exception:
        await session.rollback()
        logger.exception("Upsert workspace MCP server failed")
        raise
    finally:
        await session.close()


@router.delete("/mcp/servers/{server_id}", response_model=DeleteResponse)
async def delete_workspace_mcp_server(server_id: str, workspace_id: str = Query(..., alias="workspaceId")):
    session = session_factory.create_session()
    try:
        ok = await WorkspaceMcpService(session).delete_server(workspace_id, server_id)
        await session.commit()
        return DeleteResponse(ok=ok, id=server_id)
    except Exception:
        await session.rollback()
        logger.exception("Delete workspace MCP server failed: %s", server_id)
        raise
    finally:
        await session.close()


@router.get("/mcp/tools", response_model=list[WorkspaceMcpToolSchema])
async def list_workspace_mcp_tools(workspace_id: str = Query(..., alias="workspaceId")):
    session = session_factory.create_session()
    try:
        items = await WorkspaceMcpService(session).list_tools(workspace_id)
        return [WorkspaceMcpToolSchema.model_validate(tool) for tool, _server in items]
    finally:
        await session.close()


@router.post("/mcp/tools", response_model=WorkspaceMcpToolSchema)
async def upsert_workspace_mcp_tool(body: WorkspaceMcpToolUpsertRequest):
    session = session_factory.create_session()
    try:
        record = await WorkspaceMcpService(session).save_tool(body.model_dump())
        await session.commit()
        return WorkspaceMcpToolSchema.model_validate(record)
    except Exception:
        await session.rollback()
        logger.exception("Upsert workspace MCP tool failed")
        raise
    finally:
        await session.close()


@router.delete("/mcp/tools/{tool_id}", response_model=DeleteResponse)
async def delete_workspace_mcp_tool(tool_id: str, workspace_id: str = Query(..., alias="workspaceId")):
    session = session_factory.create_session()
    try:
        ok = await WorkspaceMcpService(session).delete_tool(workspace_id, tool_id)
        await session.commit()
        return DeleteResponse(ok=ok, id=tool_id)
    except Exception:
        await session.rollback()
        logger.exception("Delete workspace MCP tool failed: %s", tool_id)
        raise
    finally:
        await session.close()


@router.post("/mcp/discover")
async def discover_mcp_tools(body: dict):
    """连接到 MCP 服务器并自动发现所有可用工具。

    支持两种传输方式：
    - endpoint: HTTP (Streamable HTTP) 模式
    - command: stdio 模式（子进程，如 ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/path"]）

    返回服务器信息和工具列表。
    """
    from app.core.agent.dynamic_tools.executors.mcp_executor import discover_and_register_mcp_tools

    endpoint = body.get("endpoint")
    command = body.get("command")
    headers = body.get("headers")
    env = body.get("env")
    cwd = body.get("cwd")

    if not endpoint and not command:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="需要提供 endpoint 或 command")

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
