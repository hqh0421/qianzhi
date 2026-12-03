"""企业组织目录服务（模块 01 §9 · 01/FR-V2-3，v2.9.5）——Casdoor 目录源消费。

职责边界：目录事实源在 Casdoor（Organizations + 组织树 groups）——千智只读
消费 + 本地 TTL 缓存，**不复制部门树、不双写**；Casdoor 不可达时按陈旧缓存
降级（stale=true 显式标注），无缓存可用时返回 enabled=false 的未启用态。

Admin API：Basic 认证（admin 账号，settings.casdoor_admin_*）。
缓存：进程内 TTL（settings.casdoor_directory_cache_ttl_seconds，默认 60s）。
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

    async def _admin_call(self, endpoint: str, params: dict[str, str] | None = None) -> Any:
        """Casdoor Admin API 调用（Basic 认证）。Casdoor API 兼容 GET/POST 双形态。"""
        import httpx

        origin = settings.casdoor_origin.rstrip("/")
        params = dict(params or {})
        params.setdefault("clientId", settings.casdoor_client_id)
        response = await httpx.AsyncClient(verify=False).get(
            f"{origin}/api/{endpoint}",
            params=params,
            auth=(settings.casdoor_admin_username, settings.casdoor_admin_password),
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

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
            orgs = await self._admin_call(
                "get-organization", {"id": f"admin/{org_name}"} if "/" not in org_name else {"id": org_name}
            )
            groups = await self._admin_call(
                "get-groups", {"owner": org_name, "pageSize": 1000}
            )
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
