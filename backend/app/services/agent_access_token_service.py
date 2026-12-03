"""开放接入面（模块 07 §11）：个人接入凭据服务（07/FR-V2-4）。

安全口径：
- 明文令牌（``qat_`` 前缀 + 32 字节 urlsafe）只在签发响应出现一次；库中仅存 sha256；
- 撤销即失效——MCP Server 每次调用实时查哈希（无缓存旁路）；
- 每次签发/撤销/调用留审计（调用审计含凭据 ID 与动作名，不含查询内容）。
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_access_token import AgentAccessToken
from app.services.identity_service import append_audit_log

TOKEN_PREFIX = "qat_"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def authenticate_access_token(
    session: AsyncSession, token: str
) -> AgentAccessToken | None:
    """MCP Server 每次调用的实时鉴权：哈希查表 + active 校验 + last_used 回写。"""
    if not token.startswith(TOKEN_PREFIX):
        return None
    row = (
        await session.execute(
            select(AgentAccessToken).where(AgentAccessToken.token_hash == hash_token(token))
        )
    ).scalar_one_or_none()
    if row is None or row.status != "active":
        return None
    row.last_used_at = datetime.now(UTC)
    await session.commit()
    return row


def serialize_token(row: AgentAccessToken) -> dict[str, Any]:
    def iso(value: datetime | None) -> str | None:
        return value.isoformat() if value else None

    return {
        "id": row.id,
        "workspaceId": row.workspace_id,
        "userId": row.user_id,
        "name": row.name,
        "tokenPrefix": row.token_prefix,
        "status": row.status,
        "lastUsedAt": iso(row.last_used_at),
        "revokedAt": iso(row.revoked_at),
        "createdAt": iso(row.created_at),
    }


class AgentAccessTokenService:
    """个人接入凭据：签发 / 列表 / 撤销（07/FR-V2-4）。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def issue(
        self, workspace_id: str, *, actor_id: str, name: str = "接入凭据"
    ) -> tuple[AgentAccessToken, str]:
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        row = AgentAccessToken(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            user_id=actor_id or "",
            name=name[:120] or "接入凭据",
            token_hash=hash_token(token),
            token_prefix=token[:10],
            status="active",
            created_by=actor_id,
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        try:
            await append_audit_log(
                self.session,
                workspace_id=workspace_id,
                actor_id=actor_id,
                action="access_token.issued",
                resource_type="agent_access_token",
                resource_id=row.id,
                metadata={"token_prefix": row.token_prefix},
            )
            await self.session.commit()
        except Exception:
            pass
        return row, token

    async def list(self, workspace_id: str, *, user_id: str | None = None) -> list[AgentAccessToken]:
        stmt = select(AgentAccessToken).where(AgentAccessToken.workspace_id == workspace_id)
        if user_id:
            stmt = stmt.where(AgentAccessToken.user_id == user_id)
        rows = (await self.session.execute(stmt.order_by(AgentAccessToken.created_at.desc()))).scalars().all()
        return list(rows)

    async def revoke(
        self, workspace_id: str, token_id: str, *, actor_id: str
    ) -> AgentAccessToken | None:
        row = await self.session.get(AgentAccessToken, token_id)
        if row is None or row.workspace_id != workspace_id:
            return None
        if row.status != "revoked":
            row.status = "revoked"
            row.revoked_at = datetime.now(UTC)
            await self.session.commit()
            try:
                await append_audit_log(
                    self.session,
                    workspace_id=workspace_id,
                    actor_id=actor_id,
                    action="access_token.revoked",
                    resource_type="agent_access_token",
                    resource_id=row.id,
                    metadata={"token_prefix": row.token_prefix},
                )
                await self.session.commit()
            except Exception:
                pass
        return row
