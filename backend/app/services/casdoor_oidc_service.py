"""Casdoor OIDC 统一登录（P25 试点，授权码 + PKCE）。

职责边界：只负责"用 code 换身份 + 绑定票据"，用户解析/JIT/绑定在
identity_service 与 auth 路由完成——Casdoor 故障只影响新登录，
已签发会话（AuthSession）不受影响（统一登录改造方案 §0）。

绑定票据：经 PostgreSQL ``oidc_binding_tickets`` 表持久化存储（SHA-256 哈希、
5 分钟 TTL、原子单次消费），支持多实例与重启恢复（12/4.1b）。
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.oidc_binding_ticket import OidcBindingTicket

_TICKET_TTL_SECONDS = 300


class CasdoorOidcError(ValueError):
    """统一登录失败（配置缺失/授权码无效/身份获取失败），message 可直接给用户。"""


def enabled() -> bool:
    return bool(settings.casdoor_origin and settings.casdoor_client_id and settings.casdoor_client_secret)


async def exchange_and_fetch_profile(code: str, code_verifier: str, redirect_uri: str | None = None) -> dict[str, str]:
    """授权码 + PKCE verifier 换 access_token，再拉 userinfo 得标准 claims。"""
    if not enabled():
        raise CasdoorOidcError("统一登录未配置，请联系管理员")
    data = {
        "grant_type": "authorization_code",
        "client_id": settings.casdoor_client_id,
        "client_secret": settings.casdoor_client_secret,
        "code": code,
        "code_verifier": code_verifier,
    }
    if redirect_uri:
        data["redirect_uri"] = redirect_uri
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            token_res = await client.post(
                f"{settings.casdoor_origin.rstrip('/')}/api/login/oauth/access_token",
                data=data,
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise CasdoorOidcError("统一登录服务暂不可用，请稍后重试或使用密码登录") from exc
    if token_res.status_code != 200:
        raise CasdoorOidcError("统一登录授权码无效或已过期，请重新发起登录")
    token = token_res.json()
    access_token = token.get("access_token")
    if not access_token:
        raise CasdoorOidcError("统一登录授权码无效或已过期，请重新发起登录")

    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            user_res = await client.get(
                f"{settings.casdoor_origin.rstrip('/')}/api/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as exc:
        raise CasdoorOidcError("统一登录身份获取失败，请重新发起登录") from exc
    if user_res.status_code != 200:
        raise CasdoorOidcError("统一登录身份获取失败，请重新发起登录")
    claims = user_res.json()
    sub = str(claims.get("sub") or claims.get("id") or "")
    if not sub:
        raise CasdoorOidcError("统一登录身份缺少 sub，请检查 Casdoor 应用配置")
    return {
        "sub": sub,
        "username": str(claims.get("preferred_username") or claims.get("name") or ""),
        "name": str(claims.get("displayName") or claims.get("name") or claims.get("preferred_username") or ""),
        "email": str(claims.get("email") or ""),
        "organization": str(claims.get("organization") or ""),
    }


def _hash_ticket(ticket: str) -> str:
    return hashlib.sha256(ticket.encode("utf-8")).hexdigest()


async def create_binding_ticket(session: AsyncSession, profile: dict[str, str]) -> str:
    """Persist a single-use binding ticket hash in PostgreSQL and clean expired rows."""
    now = datetime.now(timezone.utc)
    await session.execute(delete(OidcBindingTicket).where(OidcBindingTicket.expires_at < now))
    ticket = secrets.token_urlsafe(24)
    session.add(
        OidcBindingTicket(
            ticket_hash=_hash_ticket(ticket),
            profile=dict(profile),
            expires_at=now + timedelta(seconds=_TICKET_TTL_SECONDS),
        )
    )
    await session.flush()
    return ticket


async def consume_binding_ticket(session: AsyncSession, ticket: str) -> dict[str, str] | None:
    """Atomically consume a valid, unexpired binding ticket once."""
    normalized = str(ticket or "").strip()
    if not normalized:
        return None
    now = datetime.now(timezone.utc)
    stmt = (
        delete(OidcBindingTicket)
        .where(
            OidcBindingTicket.ticket_hash == _hash_ticket(normalized),
            OidcBindingTicket.expires_at >= now,
        )
        .returning(OidcBindingTicket.profile)
    )
    result = await session.execute(stmt)
    profile = result.scalar_one_or_none()
    if not isinstance(profile, dict):
        return None
    return {str(k): str(v) for k, v in profile.items()}
