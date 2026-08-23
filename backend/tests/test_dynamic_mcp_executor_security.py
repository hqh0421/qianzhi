from __future__ import annotations

import pytest

from app.core.agent import mcp_client
from app.core.agent.dynamic_tools.executors import mcp_executor


@pytest.mark.asyncio
async def test_dynamic_mcp_direct_executor_rejects_private_destination(monkeypatch):
    monkeypatch.setattr(mcp_executor.settings, "integration_allow_private_network", False)

    result = await mcp_executor.execute_mcp_tool(
        "private_mcp",
        {
            "useMcpProtocol": False,
            "endpoint": "http://127.0.0.1/mcp",
            "toolName": "private_mcp",
        },
        {},
    )

    assert result.ok is False
    assert "MCP 执行失败" in result.summary


@pytest.mark.asyncio
async def test_mcp_http_transport_validates_every_redirect(monkeypatch):
    validated: list[str] = []

    async def validate(url: str, *, allow_private_network: bool = False) -> str:
        validated.append(url)
        if "internal" in url:
            raise ValueError("blocked redirect")
        return url

    class Response:
        is_redirect = True
        headers = {"location": "http://internal.local/mcp"}
        url = "https://public.example/mcp"

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False

        async def post(self, *_args, **_kwargs):
            return Response()

        async def aclose(self):
            return None

    monkeypatch.setattr(mcp_client, "validate_outbound_url", validate)
    monkeypatch.setattr(mcp_client.httpx, "AsyncClient", Client)

    transport = mcp_client.HttpMcpTransport("https://public.example/mcp")
    await transport.connect()

    with pytest.raises(ValueError, match="blocked redirect"):
        await transport.send({"jsonrpc": "2.0", "id": 1, "method": "ping"})

    assert validated == ["https://public.example/mcp", "http://internal.local/mcp"]
