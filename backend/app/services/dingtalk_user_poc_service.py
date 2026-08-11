"""Non-invasive DingTalk dws user-auth and service-discovery POC."""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
from typing import Any

from app.config import settings

DINGTALK_DWS_MIN_VERSION = "1.0.15"
DINGTALK_DWS_BASELINE_PRODUCTS = (
    "aitable",
    "approval",
    "attendance",
    "calendar",
    "chat",
    "contact",
    "devdoc",
    "ding",
    "doc",
    "drive",
    "mail",
    "minutes",
    "report",
    "sheet",
    "todo",
    "wiki",
)


class DingTalkUserPocService:
    """Discover dws contracts without reading credentials or business data."""

    async def discover(self) -> dict[str, Any]:
        executable = shutil.which(settings.dingtalk_dws_executable)
        if not settings.dingtalk_dws_poc_enabled or not executable:
            return {
                "available": False,
                "mode": "offline_baseline",
                "minimumVersion": DINGTALK_DWS_MIN_VERSION,
                "authFlows": ["browser_loopback", "device_flow"],
                "products": list(DINGTALK_DWS_BASELINE_PRODUCTS),
                "enterpriseAppConnectorPreserved": True,
            }
        payload = await self._run_schema(executable)
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return {
            "available": True,
            "mode": "live_schema",
            "minimumVersion": DINGTALK_DWS_MIN_VERSION,
            "authFlows": ["browser_loopback", "device_flow"],
            "products": self._extract_products(payload),
            "schemaSha256": hashlib.sha256(canonical).hexdigest(),
            "enterpriseAppConnectorPreserved": True,
        }

    async def _run_schema(self, executable: str) -> dict[str, Any]:
        process = await asyncio.create_subprocess_exec(
            executable,
            "schema",
            "--all",
            "--format",
            "json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=20.0)
        except TimeoutError:
            process.kill()
            await process.communicate()
            raise ValueError("dws 服务发现超时")
        if process.returncode != 0 or len(stdout) > 5_000_000:
            raise ValueError("dws 服务发现失败或响应超过安全上限")
        try:
            payload = json.loads(stdout)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("dws Schema 响应无法解析") from exc
        if not isinstance(payload, dict):
            raise ValueError("dws Schema 响应格式不兼容")
        return payload

    @staticmethod
    def _extract_products(payload: dict[str, Any]) -> list[str]:
        candidates: set[str] = set()

        def visit(value: Any) -> None:
            if isinstance(value, dict):
                for key in ("product", "productId", "service", "serviceId"):
                    item = value.get(key)
                    if isinstance(item, str) and item.strip():
                        candidates.add(item.strip().casefold())
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)

        visit(payload)
        return sorted(item for item in candidates if item.replace("-", "").isalnum())
