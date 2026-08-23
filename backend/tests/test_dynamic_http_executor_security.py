from __future__ import annotations

import pytest

from app.core.agent.dynamic_tools.executors import http_executor


@pytest.mark.asyncio
async def test_dynamic_http_executor_rejects_private_destination(monkeypatch):
    monkeypatch.setattr(http_executor.settings, "integration_allow_private_network", False)

    result = await http_executor.execute_http_tool(
        {"method": "GET", "url": "http://127.0.0.1/internal"},
        {},
    )

    assert result.ok is False
    assert "动态 HTTP 工具执行失败" in result.summary


@pytest.mark.asyncio
async def test_dynamic_http_executor_validates_every_redirect(monkeypatch):
    validated: list[str] = []

    async def validate(url: str, *, allow_private_network: bool = False) -> str:
        validated.append(url)
        if "internal" in url:
            raise ValueError("blocked redirect")
        return url

    class Response:
        is_redirect = True
        headers = {"location": "http://internal.local/secret"}
        url = "https://public.example/start"

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def request(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(http_executor, "validate_outbound_url", validate)
    monkeypatch.setattr(http_executor.httpx, "AsyncClient", Client)

    result = await http_executor.execute_http_tool(
        {"method": "GET", "url": "https://public.example/start"},
        {},
    )

    assert result.ok is False
    assert validated == ["https://public.example/start", "http://internal.local/secret"]
