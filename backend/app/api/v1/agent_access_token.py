"""个人接入凭据 API（模块 07 §11 · 07/FR-V2-4）。

凭据按用户签发/列表/撤销——个人作用域（列表只见自己的），撤销本人凭据
无需管理员；审计动作 access_token.issued/revoked。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    require_csrf_token,
)
from app.db.session_factory import session_factory
from app.services.agent_access_token_service import (
    AgentAccessTokenService,
    serialize_token,
)

router = APIRouter(dependencies=[Depends(current_workspace_context)])


class TokenCreateBody(BaseModel):
    name: str = Field(default="接入凭据", max_length=120)


@router.post("")
async def issue_token(body: TokenCreateBody, context: WorkspaceContext = Depends(current_workspace_context)):
    """签发个人接入凭据——明文令牌仅本次响应返回一次。"""
    async with session_factory.create_session() as session:
        row, token = await AgentAccessTokenService(session).issue(
            context.workspace_id,
            actor_id=context.user.id if context.user else None,
            name=body.name,
        )
        data = serialize_token(row)
        data["token"] = token  # 仅此一次
        return data


@router.get("")
async def list_tokens(context: WorkspaceContext = Depends(current_workspace_context)):
    """列出本人接入凭据（个人作用域，不含哈希/明文）。"""
    async with session_factory.create_session() as session:
        rows = await AgentAccessTokenService(session).list(
            context.workspace_id, user_id=context.user.id if context.user else None
        )
        return {"items": [serialize_token(r) for r in rows]}


@router.post("/{token_id}/revoke")
async def revoke_token(
    token_id: str, context: WorkspaceContext = Depends(current_workspace_context)
):
    """撤销凭据——撤销后既有客户端连接立即失效（MCP Server 实时查表）。"""
    async with session_factory.create_session() as session:
        row = await AgentAccessTokenService(session).revoke(
            context.workspace_id,
            token_id,
            actor_id=context.user.id if context.user else None,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Token not found")
        return serialize_token(row)
