"""组合 Creator 入口（V30-WP-CR-1，薄）：终端用户视角的单一聚合只读端点。

①已接入的外部 MCP server 列表（复用既有接入面与权限——接入/删除动作仍在
/mcp/servers，需 integration.manage）；②我的计划列表（draft/approved/pinned，
钉住动作与 PLAN-3 一致，在计划页执行）。不做策略 Creator、不做能力编辑器
（拆解 §2.8 边界）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1.identity import WorkspaceContext, current_workspace_context
from app.db.session_factory import session_factory
from app.services import agent_plan_service, identity_service
from app.services.workspace_mcp_service import WorkspaceMcpService

router = APIRouter(prefix="/api/v1/creator", tags=["creator"])

_CREATOR_PLAN_STATUSES = {"draft", "approved", "pinned"}


@router.get("/entry", dependencies=[Depends(current_workspace_context)])
async def creator_entry(context: WorkspaceContext = Depends(current_workspace_context)):
    """聚合入口：server 列表（凭据零出）+ 我的计划（按可见性过滤）+ 动作权限标记。

    AC2：无 integration.manage 成员——server 列表可见、canManage=false（前端禁用
    接入动作，动作本身仍由 /mcp/servers 写路径的 403 兜底）。
    """
    session = session_factory.create_session()
    try:
        servers = await WorkspaceMcpService(session).list_servers(context.workspace_id)
    finally:
        await session.close()
    plans, _total = await agent_plan_service.list_plans(context.workspace_id, limit=100)
    can_manage = identity_service.has_capability(context.role, "integration.manage")
    return {
        "canManage": can_manage,
        "servers": [
            {
                "id": server.id,
                "name": server.name,
                "description": server.description or "",
                "endpoint": server.endpoint or "",
                "enabled": bool(server.enabled),
            }
            for server in servers
        ],
        "plans": [
            {
                "id": plan.id,
                "title": plan.title,
                "status": plan.status,
                "planRevision": plan.plan_revision,
                "updatedAt": plan.updated_at.isoformat() if plan.updated_at else None,
            }
            for plan in plans
            if plan.status in _CREATOR_PLAN_STATUSES
        ][:20],
    }


__all__ = ["router"]
