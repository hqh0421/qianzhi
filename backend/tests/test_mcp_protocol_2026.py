"""10/FR-V2-1：MCP 客户端 2026-07-28 协议对齐回归。

覆盖：无状态协商（server/discover 探测，无握手、_meta 版本、Mcp-Method 头）、
旧协议回退握手与 session 回显、MRTR input_required 呈现与重试、ttlMs 工具列表缓存
（private 实例内 / public 进程内跨实例共享）。
"""

from __future__ import annotations

import json
import time

import httpx
import pytest

from app.core.agent import mcp_client as mcp_client_module
from app.core.agent.mcp_client import McpClient

# post 形参名 json 会遮蔽 json 模块，测试内统一用 json_module
json_module = json


class _RecordingClient:
    """替代 httpx.AsyncClient：转发到 MockTransport 并把每个请求记入 log。"""

    def __init__(self, transport: httpx.MockTransport, log: list[dict] | None = None):
        self._transport = transport
        self.log = log if log is not None else []

    async def post(self, url, headers=None, json=None, **kwargs):
        request = httpx.Request("POST", url, headers=headers or {}, json=json)
        body = json_module.loads(request.content) if request.content else {}
        print("FAKE post:", body.get("method"), "| content len:", len(request.content))
        self.log.append({"method": body.get("method"), "body": body, "headers": dict(request.headers)})
        return await self._transport.handle_async_request(request)

    async def aclose(self):
        return None


@pytest.fixture(autouse=True)
def _restore_httpx_and_cache(monkeypatch):
    # 单元测试直连假传输，跳过出站 DNS 校验与私网限制
    monkeypatch.setattr(mcp_client_module.settings, "integration_allow_private_network", True)
    mcp_client_module._PUBLIC_TOOLS_CACHE.clear()
    saved_async_client = httpx.AsyncClient
    yield
    httpx.AsyncClient = saved_async_client
    mcp_client_module._PUBLIC_TOOLS_CACHE.clear()


def _make_server(handler, *, log: list[dict] | None = None) -> None:
    def factory(**kwargs):
        return _RecordingClient(httpx.MockTransport(handler), log)

    mcp_client_module.httpx.AsyncClient = staticmethod(factory)


def _rpc(method: str, result: dict | None = None, error: dict | None = None) -> httpx.Response:
    body: dict = {"jsonrpc": "2.0", "id": "x"}
    if error is not None:
        body["error"] = {"code": error.get("code", -32601), "message": error.get("message", "not found")}
    else:
        body["result"] = result or {}
    return httpx.Response(200, json=body, headers={"content-type": "application/json"})


def _request_methods(log: list[dict]) -> list[str | None]:
    """只取请求（带 id），JSON-RPC 通知无 id 不计入。"""
    return [entry["method"] for entry in log if "id" in entry["body"]]


@pytest.mark.asyncio
async def test_stateless_negotiation_skips_handshake_and_sends_meta() -> None:
    log: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            return _rpc(method, {
                "protocolVersions": ["2026-07-28"],
                "serverInfo": {"name": "new-mcp", "version": "2.0"},
                "capabilities": {"tools": {}},
            })
        if method == "tools/list":
            params = body.get("params") or {}
            meta = params.get("_meta") or {}
            assert meta.get("io.modelcontextprotocol/protocolVersion") == "2026-07-28"
            assert "io.modelcontextprotocol/clientInfo" in meta
            assert request.headers.get("Mcp-Method") == "tools/list", "SEP-2243 请求头"
            assert request.headers.get("Mcp-Name") == "new-mcp"
            assert "Mcp-Session-Id" not in request.headers, "无状态模式不得发送 session"
            return _rpc(method, {
                "resultType": "complete",
                "tools": [{"name": "ping_tool", "description": "t"}],
                "ttlMs": 60000,
                "cacheScope": "private",
            })
        return _rpc(method, {})

    _make_server(handler, log=log)
    client = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client:
        assert client._server_info.protocol_version == "2026-07-28"
        assert client._mode == "stateless"
        tools = await client.list_tools()
        assert [t.name for t in tools] == ["ping_tool"]

    assert _request_methods(log) == ["server/discover", "tools/list"], "2026-07-28 已删除握手"


@pytest.mark.asyncio
async def test_legacy_server_falls_back_to_handshake_with_session() -> None:
    log: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            return _rpc(method, error={"code": -32601, "message": "method not found"})
        if method == "initialize":
            assert body["params"]["protocolVersion"] == "2025-11-25"
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": "x", "result": {
                    "protocolVersion": "2025-11-25",
                    "serverInfo": {"name": "old-mcp", "version": "1.0"},
                    "capabilities": {"tools": {}},
                }},
                headers={"Mcp-Session-Id": "legacy-session-1", "content-type": "application/json"},
            )
        if method == "tools/list":
            assert request.headers.get("Mcp-Session-Id") == "legacy-session-1", "旧协议必须回显 session"
            assert request.headers.get("MCP-Protocol-Version") == "2025-11-25"
            return _rpc(method, {"tools": [{"name": "old_tool"}]})
        return _rpc(method, {})

    _make_server(handler, log=log)
    client = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client:
        assert client._server_info.protocol_version == "2025-11-25"
        assert client._mode == "legacy"
        tools = await client.list_tools()
        assert [t.name for t in tools] == ["old_tool"]

    assert _request_methods(log) == ["server/discover", "initialize", "tools/list"]


@pytest.mark.asyncio
async def test_input_required_surfaces_and_mrtr_retry() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            return _rpc(method, {
                "protocolVersions": ["2026-07-28"],
                "serverInfo": {"name": "new-mcp", "version": "2.0"},
            })
        if method == "tools/list":
            return _rpc(method, {"resultType": "complete", "tools": [{"name": "form_tool"}]})
        if method == "tools/call":
            calls.append(body["params"])
            if len(calls) == 1:
                return _rpc(method, {
                    "resultType": "input_required",
                    "content": [{"type": "text", "text": "请补充邮箱"}],
                    "inputRequests": [{"type": "string", "id": "email", "prompt": "邮箱地址"}],
                })
            assert body["params"].get("inputResponses") == {"email": "a@b.c"}, "MRTR 重试必须携带补充输入"
            return _rpc(method, {
                "resultType": "complete",
                "content": [{"type": "text", "text": "done"}],
            })
        return _rpc(method, {})

    _make_server(handler)
    client = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client:
        first = await client.call_tool("form_tool", {})
        assert first.input_required is True
        assert first.input_requests and first.input_requests[0]["id"] == "email"
        assert first.ok is True, "input_required 不是错误，必须显式呈现而非挂起或误报失败"
        retry = await client.call_tool("form_tool", {}, input_responses={"email": "a@b.c"})
        assert retry.input_required is False
        assert retry.ok is True
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_ttl_cache_prevents_refetch_within_ttl() -> None:
    fetches = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fetches
        print("HANDLER got content:", repr(request.content[:120]))
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            return _rpc(method, {"protocolVersions": ["2026-07-28"], "serverInfo": {"name": "n"}})
        if method == "tools/list":
            fetches += 1
            return _rpc(method, {
                "resultType": "complete",
                "tools": [{"name": "t1"}],
                "ttlMs": 600000,
                "cacheScope": "public",
            })
        return _rpc(method, {})

    _make_server(handler)
    client = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client:
        first = await client.list_tools()
        second = await client.list_tools()
    assert [t.name for t in first] == ["t1"]
    assert [t.name for t in second] == ["t1"]
    assert fetches == 1, "ttl 内的第二次 list_tools 必须走缓存"


@pytest.mark.asyncio
async def test_ttl_cache_expires_and_refetches() -> None:
    fetches = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fetches
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            return _rpc(method, {"protocolVersions": ["2026-07-28"], "serverInfo": {"name": "n"}})
        if method == "tools/list":
            fetches += 1
            return _rpc(method, {
                "resultType": "complete",
                "tools": [{"name": f"t{fetches}"}],
                "ttlMs": 1,
                "cacheScope": "private",
            })
        return _rpc(method, {})

    _make_server(handler)
    client = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client:
        first = await client.list_tools()
        time.sleep(0.02)
        second = await client.list_tools()
    assert first[0].name == "t1"
    assert second[0].name == "t2", "ttl 过期后必须重新拉取"


@pytest.mark.asyncio
async def test_public_scope_cache_shared_across_instances() -> None:
    fetches = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fetches
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            return _rpc(method, {"protocolVersions": ["2026-07-28"], "serverInfo": {"name": "n"}})
        if method == "tools/list":
            fetches += 1
            return _rpc(method, {
                "resultType": "complete",
                "tools": [{"name": "shared"}],
                "ttlMs": 600000,
                "cacheScope": "public",
            })
        return _rpc(method, {})

    _make_server(handler)
    client_a = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client_a:
        await client_a.initialize()
        tools_a = await client_a.list_tools()
    client_b = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client_b:
        await client_b.initialize()
        tools_b = await client_b.list_tools()
    assert [t.name for t in tools_a] == ["shared"]
    assert [t.name for t in tools_b] == ["shared"]
    assert fetches == 1, "public 作用域应在进程内跨实例共享"


@pytest.mark.asyncio
async def test_stateless_ping_uses_discover() -> None:
    discover_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal discover_calls
        body = json.loads(request.content)
        method = body.get("method")
        if method == "server/discover":
            discover_calls += 1
            return _rpc(method, {"protocolVersions": ["2026-07-28"], "serverInfo": {"name": "n"}})
        return _rpc(method, {})

    _make_server(handler)
    client = McpClient.http(endpoint="https://mcp.example.com/v1")
    async with client:
        after_init = discover_calls
        assert await client.ping() is True
    assert after_init == 1, "协商恰好探测一次"
    assert discover_calls == 2, "无状态模式 ping 走 server/discover（协议级 ping 已删除）"
