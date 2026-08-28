from __future__ import annotations

import httpx
import pytest

from app.services.rpa_worker_service import RpaWorkerError, RpaWorkerService


@pytest.mark.asyncio
async def test_rpa_worker_client_validates_run_identity() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"runId": "other", "status": "succeeded", "steps": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RpaWorkerError, match="无效运行结果"):
            await RpaWorkerService(client).run(
                run_id="expected",
                workspace_id="workspace",
                user_id="user",
                browser_session_id="steel-session",
                cdp_url="ws://steel-browser:9223/devtools/browser/id",
                allowed_domains=["example.com"],
                commands=[{"action": "snapshot"}],
                timeout_seconds=10,
            )
