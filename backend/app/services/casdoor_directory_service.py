"""企业组织目录服务（模块 01 §9 · 01/FR-V2-3，v2.9.5）——Casdoor 目录源消费。

职责边界：目录事实源在 Casdoor（Organizations + 组织树 groups）——千智只读
消费 + 本地 TTL 缓存，**不复制部门树、不双写**；Casdoor 不可达时按陈旧缓存
降级（stale=true 显式标注），无缓存可用时返回 enabled=false 的未启用态。

Admin API：Basic 认证（admin 账号，settings.casdoor_admin_*）。
缓存：进程内 TTL（settings.casdoor_directory_cache_ttl_seconds，默认 60s）。
写路径（v2.11.0 薄管理页代理）：分组增删改 + 成员归属——事实源仍在 Casdoor，
千智仅代理转发并留审计；API 形态按 Casdoor 文档对接，真网关演练待部署环境。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("service.casdoor_directory")

_CACHE_TTL_FALLBACK = 60


@dataclass
class DirectorySnapshot:
    """组织目录快照：组织 + 分组树（扁平列表，前端组装层级）+ 降级标记。"""

    org_name: str
    org_display_name: str
    groups: list[dict[str, Any]] = field(default_factory=list)
    fetched_at: float = 0.0
    stale: bool = False


async def admin_call(
    endpoint: str,
    *,
    params: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    method: str = "GET",
) -> Any:
    """Casdoor Admin API 调用（Basic 认证）。错误如实上抛，由调用方决定降级。"""
    import httpx

    origin = settings.casdoor_origin.rstrip("/")
    params = dict(params or {})
    params.setdefault("clientId", settings.casdoor_client_id)
    async with httpx.AsyncClient(verify=False) as client:
        response = await client.request(
            method,
            f"{origin}/api/{endpoint}",
            params=params,
            json=payload,
            auth=(settings.casdoor_admin_username, settings.casdoor_admin_password),
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()


async def _audit_write(org_name: str, actor_id: str | None, action: str, subject: str, metadata: dict) -> None:
    """目录写动作审计（workspace 作用域外，org 记入元数据）。"""
    try:
        from app.db.session_factory import session_factory
        from app.services.identity_service import append_audit_log

        async with session_factory.create_session() as session:
            await append_audit_log(
                session,
                workspace_id=None,
                actor_id=actor_id,
                action=action,
                resource_type="casdoor_directory",
                resource_id=subject,
                metadata={"org": org_name, **metadata},
            )
            await session.commit()
    except Exception:
        logger.exception("Failed to append directory write audit: %s %s", action, subject)


class CasdoorDirectoryService:
    """Casdoor 组织目录消费（只读 + TTL 缓存 + 陈旧降级）。"""

    def __init__(self):
        self._cache: DirectorySnapshot | None = None
        self._cache_key: tuple[str, str] | None = None  # (origin, org_name)

    def _is_enabled(self) -> bool:
        return bool(
            settings.casdoor_origin
            and settings.casdoor_admin_username
            and settings.casdoor_admin_password
        )

    async def get_directory_tree(self, org_name: str, *, force_refresh: bool = False) -> dict[str, Any]:
        """返回组织目录树快照（TTL 缓存 → Casdoor → 陈旧降级 → 未启用态）。"""
        if not self._is_enabled():
            return {"enabled": False, "reason": "casdoor_admin_not_configured", "groups": []}

        now = time.monotonic()
        ttl = settings.casdoor_directory_cache_ttl_seconds or _CACHE_TTL_FALLBACK
        if (
            not force_refresh
            and self._cache is not None
            and self._cache_key == (settings.casdoor_origin, org_name)
            and now - self._cache.fetched_at < ttl
        ):
            snapshot = self._cache
            return {
                "enabled": True,
                "stale": False,
                "org": snapshot.org_name,
                "orgDisplayName": snapshot.org_display_name,
                "groups": snapshot.groups,
            }

        try:
            orgs = await admin_call(
                "get-organization", params={"id": f"admin/{org_name}"} if "/" not in org_name else {"id": org_name}
            )
            groups = await admin_call("get-groups", params={"owner": org_name, "pageSize": 1000})
            org = orgs if isinstance(orgs, dict) else (orgs[0] if isinstance(orgs, list) and orgs else {})
            group_rows = groups if isinstance(groups, list) else (groups.get("data") if isinstance(groups, dict) else [])
            snapshot = DirectorySnapshot(
                org_name=org.get("name", org_name),
                org_display_name=org.get("displayName", org_name),
                groups=group_rows or [],
                fetched_at=time.monotonic(),
            )
            self._cache = snapshot
            self._cache_key = (settings.casdoor_origin, org_name)
            return {
                "enabled": True,
                "stale": False,
                "org": snapshot.org_name,
                "orgDisplayName": snapshot.org_display_name,
                "groups": snapshot.groups,
            }
        except Exception as exc:
            logger.warning(
                "Casdoor directory fetch failed (org=%s): %s——按陈旧缓存降级", org_name, str(exc)[:200]
            )
            if (
                self._cache is not None
                and self._cache_key == (settings.casdoor_origin, org_name)
            ):
                snapshot = self._cache
                return {
                    "enabled": True,
                    "stale": True,
                    "org": snapshot.org_name,
                    "orgDisplayName": snapshot.org_display_name,
                    "groups": snapshot.groups,
                }
            return {
                "enabled": True,
                "stale": True,
                "org": org_name,
                "orgDisplayName": org_name,
                "groups": [],
                "error": str(exc)[:300],
            }


# ── 写路径代理（v2.11.0 薄管理页：千智转发 Casdoor Admin API，事实源不变） ──


async def create_group(org_name: str, *, name: str, display_name: str, parent_id: str = "", actor_id: str | None = None) -> dict[str, Any]:
    payload = {"owner": org_name, "name": name, "displayName": display_name, "parentId": parent_id}
    result = await admin_call("add-group", payload=payload, method="POST")
    await _audit_write(org_name, actor_id, "directory.group_created", name, {"parentId": parent_id})
    return result


async def update_group(org_name: str, *, name: str, display_name: str, actor_id: str | None = None) -> dict[str, Any]:
    result = await admin_call(
        "update-group", payload={"owner": org_name, "name": name, "displayName": display_name}, method="POST"
    )
    await _audit_write(org_name, actor_id, "directory.group_updated", name, {"displayName": display_name})
    return result


async def delete_group(org_name: str, *, name: str, actor_id: str | None = None) -> dict[str, Any]:
    result = await admin_call("delete-group", payload={"id": f"{org_name}/{name}"}, method="POST")
    await _audit_write(org_name, actor_id, "directory.group_deleted", name, {})
    return result


async def set_user_group(org_name: str, *, user_name: str, group: str, actor_id: str | None = None) -> dict[str, Any]:
    """成员归属：更新 Casdoor 用户分组字段（Casdoor 模型一人一组；多归属由上层组合）。"""
    user = await admin_call("get-user", params={"id": f"{org_name}/{user_name}"})
    payload = dict(user) if isinstance(user, dict) else {"owner": org_name, "name": user_name}
    payload["group"] = group
    result = await admin_call("update-user", payload=payload, method="POST")
    await _audit_write(org_name, actor_id, "directory.member_group_set", user_name, {"group": group})
    return result
