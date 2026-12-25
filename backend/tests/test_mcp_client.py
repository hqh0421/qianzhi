"""MCP JSON-RPC 2.0 客户端单元测试。

覆盖:
- JSON-RPC 请求/响应构建和解析
- HttpMcpTransport 基本行为
- McpClient initialize / list_tools / call_tool
- 错误处理
- 工具发现流程

运行:
    cd backend
    python -m pytest tests/test_mcp_client.py -v
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.agent import mcp_client as mcp_client_module
from app.core.agent.mcp_client import (
    JSONRPC_VERSION,
    MCP_PROTOCOL_VERSION,
    HttpMcpTransport,
    McpClient,
    McpError,
    McpServerInfo,
    McpToolInfo,
    StdioMcpTransport,
    _build_request,
    _parse_response,
    discover_mcp_tools,
)


@pytest.fixture(autouse=True)
def _allow_private_network_and_reset_cache(monkeypatch):
    monkeypatch.setattr(mcp_client_module.settings, "integration_allow_private_network", True)
    mcp_client_module._PUBLIC_TOOLS_CACHE.clear()
    yield
    mcp_client_module._PUBLIC_TOOLS_CACHE.clear()


@pytest.fixture
def sample_mcp_initialize_response():
    """返回一个标准的 MCP initialize 响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-123",
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {},
            },
            "serverInfo": {
                "name": "test-server",
                "version": "1.0.0",
            },
        },
    }


@pytest.fixture
def sample_mcp_tools_list_response():
    """返回一个标准的 MCP tools/list 响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-456",
        "result": {
            "tools": [
                {
                    "name": "read_file",
                    "description": "Read a file from the filesystem",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File path"},
                        },
                        "required": ["path"],
                    },
                },
                {
                    "name": "write_file",
                    "description": "Write content to a file",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File path"},
                            "content": {"type": "string", "description": "File content"},
                        },
                        "required": ["path", "content"],
                    },
                },
                {
                    "name": "search_code",
                    "description": "Search code in the project",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query"},
                            "max_results": {"type": "integer", "description": "Max results"},
                        },
                        "required": ["query"],
                    },
                },
            ],
        },
    }


@pytest.fixture
def sample_mcp_tool_call_response():
    """返回一个标准的 MCP tools/call 响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-789",
        "result": {
            "content": [
                {
                    "type": "text",
                    "text": "File content here...",
                },
            ],
            "isError": False,
        },
    }


@pytest.fixture
def sample_mcp_error_response():
    """返回一个 MCP 错误响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-999",
        "error": {
            "code": -32602,
            "message": "Invalid params",
            "data": {"details": "Missing required parameter: path"},
        },
    }


def _mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _sequence_handler(responses: list[tuple[dict, int]]):
    call_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        if call_count >= len(responses):
            data, status = ({"jsonrpc": "2.0", "result": {}}, 200)
        else:
            data, status = responses[call_count]
        call_count += 1
        return httpx.Response(status, json=data, headers={"Content-Type": "application/json"})

    return handler

# ---------------------------------------------------------------------------
# _build_request / _parse_response
# ---------------------------------------------------------------------------


class TestJsonRpcProtocol:
    """JSON-RPC 2.0 协议基本测试。"""

    def test_build_request(self):
        req = _build_request("tools/list", {})
        assert req["jsonrpc"] == JSONRPC_VERSION
        assert req["method"] == "tools/list"
        assert req["params"] == {}
        assert "id" in req
        assert len(req["id"]) == 12

    def test_build_request_with_params(self):
        req = _build_request("tools/call", {"name": "test", "arguments": {"x": 1}})
        assert req["params"] == {"name": "test", "arguments": {"x": 1}}

    def test_parse_response_success(self):
        result = _parse_response(
            {
                "jsonrpc": "2.0",
                "id": "abc",
                "result": {"tools": [{"name": "t1"}]},
            }
        )
        assert result == {"tools": [{"name": "t1"}]}

    def test_parse_response_error(self):
        with pytest.raises(McpError) as exc_info:
            _parse_response(
                {
                    "jsonrpc": "2.0",
                    "id": "abc",
                    "error": {"code": -32601, "message": "Method not found"},
                }
            )
        assert "Method not found" in str(exc_info.value)
        assert exc_info.value.code == -32601


# ---------------------------------------------------------------------------
# HttpMcpTransport
# ---------------------------------------------------------------------------


class TestHttpMcpTransport:
    """HTTP 传输层测试。"""

    @pytest.mark.asyncio
    async def test_connect(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        await transport.connect()
        assert transport._client is not None
        await transport.close()

    @pytest.mark.asyncio
    async def test_send_request(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        seen = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal seen
            seen += 1
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": "abc", "result": {"tools": []}},
                headers={"Content-Type": "application/json"},
            )

        transport._client = _mock_client(handler)
        result = await transport.send(_build_request("tools/list", {}))
        assert result["result"]["tools"] == []
        assert seen == 1
        await transport.close()

    @pytest.mark.asyncio
    async def test_send_session_id_persistence(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(
            lambda _request: httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": "abc", "result": {}},
                headers={"Content-Type": "application/json", "Mcp-Session-Id": "sess-123"},
            )
        )

        await transport.send(_build_request("initialize", {}))
        assert transport._session_id == "sess-123"
        await transport.close()

    @pytest.mark.asyncio
    async def test_send_http_error(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(
            lambda _request: httpx.Response(500, text="Internal Server Error")
        )

        with pytest.raises(McpError) as exc_info:
            await transport.send(_build_request("tools/list", {}))
        assert "500" in str(exc_info.value)
        await transport.close()

    @pytest.mark.asyncio
    async def test_send_sse_response(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(
            lambda _request: httpx.Response(
                200,
                text='data: {"jsonrpc":"2.0","id":"abc","result":{"tools":[]}}\n\n',
                headers={"Content-Type": "text/event-stream"},
            )
        )

        result = await transport.send(_build_request("tools/list", {}))
        assert result["result"]["tools"] == []
        await transport.close()


# ---------------------------------------------------------------------------
# McpClient lifecycle
# ---------------------------------------------------------------------------


class TestMcpClientLifecycle:
    """MCP 客户端生命周期测试。"""

    @pytest.mark.asyncio
    async def test_initialize(self, sample_mcp_initialize_response):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(_sequence_handler([(sample_mcp_initialize_response, 200)]))

        client = McpClient(transport)
        info = await client.initialize(client_name="qianzhi-test")

        assert info.name == "test-server"
        assert info.version == "1.0.0"
        assert info.protocol_version == "2024-11-05"
        assert client._initialized is True
        await transport.close()

    @pytest.mark.asyncio
    async def test_list_tools(self, sample_mcp_initialize_response, sample_mcp_tools_list_response):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(
            _sequence_handler(
                [
                    (sample_mcp_initialize_response, 200),
                    (sample_mcp_tools_list_response, 200),
                ]
            )
        )

        client = McpClient(transport)
        await client.initialize()
        tools = await client.list_tools()

        assert len(tools) == 3
        assert tools[0].name == "read_file"
        assert tools[1].name == "write_file"
        assert tools[2].name == "search_code"
        assert tools[0].input_schema["required"] == ["path"]
        await transport.close()

    @pytest.mark.asyncio
    async def test_call_tool(self, sample_mcp_initialize_response, sample_mcp_tool_call_response):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(
            _sequence_handler(
                [
                    (sample_mcp_initialize_response, 200),
                    (sample_mcp_tool_call_response, 200),
                ]
            )
        )

        client = McpClient(transport)
        await client.initialize()
        result = await client.call_tool("read_file", {"path": "/test.txt"})

        assert result.ok is True
        assert result.is_error is False
        assert len(result.content) == 1
        assert result.content[0]["text"] == "File content here..."
        await transport.close()

    @pytest.mark.asyncio
    async def test_call_tool_error(self, sample_mcp_initialize_response, sample_mcp_error_response):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        transport._client = _mock_client(
            _sequence_handler(
                [
                    (sample_mcp_initialize_response, 200),
                    (sample_mcp_error_response, 200),
                ]
            )
        )

        client = McpClient(transport)
        await client.initialize()
        with pytest.raises(McpError) as exc_info:
            await client.call_tool("read_file", {})
        assert "Invalid params" in str(exc_info.value)
        await transport.close()

    @pytest.mark.asyncio
    async def test_context_manager(self, sample_mcp_initialize_response, monkeypatch):
        handler = _sequence_handler([(sample_mcp_initialize_response, 200)])
        real_async_client = httpx.AsyncClient
        monkeypatch.setattr(
            mcp_client_module.httpx,
            "AsyncClient",
            lambda **kwargs: real_async_client(transport=httpx.MockTransport(handler), **kwargs),
        )
        transport = HttpMcpTransport("http://localhost:3001/mcp")

        async with McpClient(transport) as client:
            assert client._initialized is True
            assert client.server_info is not None
        assert client._initialized is False


# ---------------------------------------------------------------------------
# 工具发现
# ---------------------------------------------------------------------------


class TestDiscoverMcpTools:
    """MCP 工具自动发现测试。"""

    @pytest.mark.asyncio
    async def test_discover_http(self, sample_mcp_initialize_response, sample_mcp_tools_list_response):
        # 直接 mock McpClient 方法
        mock_info = McpServerInfo(name="test-server", version="1.0.0", protocol_version="2024-11-05")
        mock_tools = [
            McpToolInfo(
                name="read_file",
                description="Read a file",
                input_schema={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
            ),
            McpToolInfo(
                name="write_file", description="Write a file", input_schema={"type": "object", "properties": {}}
            ),
            McpToolInfo(
                name="search_code",
                description="Search code",
                input_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            ),
        ]

        with (
            patch.object(McpClient, "connect", new_callable=AsyncMock),
            patch.object(McpClient, "initialize", new_callable=AsyncMock, return_value=mock_info),
            patch.object(McpClient, "list_tools", new_callable=AsyncMock, return_value=mock_tools),
            patch.object(McpClient, "close", new_callable=AsyncMock),
        ):
            info, tools = await discover_mcp_tools(endpoint="http://localhost:3001/mcp")

            assert info.name == "test-server"
            assert len(tools) == 3
            assert tools[0].name == "read_file"

    @pytest.mark.asyncio
    async def test_discover_initializes_once(self):
        mock_info = McpServerInfo(name="test-server", version="1.0.0", protocol_version=MCP_PROTOCOL_VERSION)
        with (
            patch.object(McpClient, "connect", new_callable=AsyncMock),
            patch.object(McpClient, "initialize", new_callable=AsyncMock, return_value=mock_info) as initialize,
            patch.object(McpClient, "list_tools", new_callable=AsyncMock, return_value=[]),
            patch.object(McpClient, "close", new_callable=AsyncMock),
        ):
            info, tools = await discover_mcp_tools(endpoint="https://mcp.example.com/mcp")

        assert info.name == "test-server"
        assert tools == []
        initialize.assert_awaited_once()


# ---------------------------------------------------------------------------
# StdioMcpTransport
# ---------------------------------------------------------------------------


class TestStdioMcpTransport:
    """stdio 传输层测试。"""

    def test_requires_command_list(self):
        """验证 command 参数必须是列表。"""
        transport = StdioMcpTransport(["echo", "hello"])
        assert transport._command == ["echo", "hello"]

    @pytest.mark.asyncio
    async def test_command_not_found_error(self):
        """验证不存在的命令会抛出 McpError。"""
        transport = StdioMcpTransport(["nonexistent-command-xyz"])
        with pytest.raises(McpError) as exc_info:
            await transport.connect()
        assert "not found" in str(exc_info.value).lower() or "MCP" in str(exc_info.value)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
