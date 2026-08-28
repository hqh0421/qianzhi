"""Narrow internal client for the isolated agent-browser RPA Worker."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings


class RpaWorkerError(RuntimeError):
    pass


class RpaWorkerService:
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def run(
        self,
        *,
        run_id: str,
        workspace_id: str,
        user_id: str,
        browser_session_id: str,
        cdp_url: str,
        allowed_domains: list[str],
        commands: list[dict[str, Any]],
        timeout_seconds: int,
    ) -> dict[str, Any]:
        if not settings.rpa_worker_enabled:
            raise RpaWorkerError("RPA Worker 未启用")
        timeout_seconds = max(5, min(timeout_seconds, settings.rpa_worker_max_timeout_seconds))
        payload = {
            "runId": run_id,
            "workspaceId": workspace_id,
            "userId": user_id,
            "browserSessionId": browser_session_id,
            "cdpUrl": cdp_url,
            "allowedDomains": allowed_domains,
            "commands": commands,
            "timeoutMs": timeout_seconds * 1000,
        }
        client = self._client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds + 5, connect=settings.rpa_worker_connect_timeout_seconds),
            trust_env=False,
        )
        owns_client = self._client is None
        try:
            response = await client.post(
                f"{settings.rpa_worker_endpoint.rstrip('/')}/v1/runs",
                headers={"Authorization": f"Bearer {settings.rpa_worker_internal_token}"},
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict) or result.get("runId") != run_id:
                raise RpaWorkerError("RPA Worker 返回了无效运行结果")
            if result.get("status") not in {"succeeded", "failed", "cancelled"}:
                raise RpaWorkerError("RPA Worker 返回了未知状态")
            return result
        except httpx.HTTPStatusError as exc:
            raise RpaWorkerError(
                f"RPA Worker 请求失败: HTTP {exc.response.status_code} {exc.response.text[:300]}"
            ) from exc
        except httpx.RequestError as exc:
            raise RpaWorkerError(f"无法连接 RPA Worker: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

    async def cancel(self, run_id: str) -> dict[str, Any]:
        client = self._client or httpx.AsyncClient(timeout=10, trust_env=False)
        owns_client = self._client is None
        try:
            response = await client.post(
                f"{settings.rpa_worker_endpoint.rstrip('/')}/v1/runs/{run_id}/cancel",
                headers={"Authorization": f"Bearer {settings.rpa_worker_internal_token}"},
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise RpaWorkerError(f"取消RPA运行失败: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()
