"""Casdoor OIDC 统一登录（P25 试点，授权码 + PKCE）。

职责边界：只负责"用 code 换身份 + 绑定票据"，用户解析/JIT/绑定在
identity_service 与 auth 路由完成——Casdoor 故障只影响新登录，
已签发会话（AuthSession）不受影响（统一登录改造方案 §0）。

绑定票据：进程内字典（5 分钟 TTL、一次性），仅够试点与单实例使用；
多实例/公网部署前必须换 Redis 或落库。
"""

from __future__ import annotations

import secrets
import time
from typing import Any

import httpx

from app.config import settings

_TICKET_TTL_SECONDS = 300
_BINDING_TICKETS: dict[str, dict[str, Any]] = {}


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


def create_binding_ticket(profile: dict[str, str]) -> str:
    ticket = secrets.token_urlsafe(24)
    _BINDING_TICKETS[ticket] = {"profile": profile, "expires_at": time.monotonic() + _TICKET_TTL_SECONDS}
    # 顺手清理过期票据，防字典无界增长
    now = time.monotonic()
    for key in [k for k, v in _BINDING_TICKETS.items() if v["expires_at"] < now]:
        _BINDING_TICKETS.pop(key, None)
    return ticket


def consume_binding_ticket(ticket: str) -> dict[str, str] | None:
    hit = _BINDING_TICKETS.pop(ticket, None)
    if not hit or hit["expires_at"] < time.monotonic():
        return None
    return hit["profile"]
