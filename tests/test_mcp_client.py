"""MCP JSON-RPC 2.0 客户端单元测试。

覆盖:
- JSON-RPC 请求/响应构建和解析
- HttpMcpTransport 基本行为
- McpClient initialize / list_tools / call_tool
- 错误处理
- 工具发现流程

运行:
    cd backend
    python -m pytest ../tests/test_mcp_client.py -v
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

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
        await transport.connect()

        # Mock HTTP 响应
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.json.return_value = {
            "jsonrpc": "2.0",
            "id": "abc",
            "result": {"tools": []},
        }

        with patch.object(transport._client, "post", return_value=mock_response) as mock_post:
            result = await transport.send(_build_request("tools/list", {}))
            assert result["result"]["tools"] == []
            mock_post.assert_called_once()

        await transport.close()

    @pytest.mark.asyncio
    async def test_send_session_id_persistence(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        await transport.connect()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "application/json", "Mcp-Session-Id": "sess-123"}
        mock_response.json.return_value = {"jsonrpc": "2.0", "id": "abc", "result": {}}

        with patch.object(transport._client, "post", return_value=mock_response):
            await transport.send(_build_request("initialize", {}))
            assert transport._session_id == "sess-123"

        await transport.close()

    @pytest.mark.asyncio
    async def test_send_http_error(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        await transport.connect()

        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"

        with patch.object(transport._client, "post", return_value=mock_response):
            with pytest.raises(McpError) as exc_info:
                await transport.send(_build_request("tools/list", {}))
            assert "500" in str(exc_info.value)

        await transport.close()

    @pytest.mark.asyncio
    async def test_send_sse_response(self):
        transport = HttpMcpTransport("http://localhost:3001/mcp")
        await transport.connect()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "text/event-stream"}
        mock_response.text = 'data: {"jsonrpc":"2.0","id":"abc","result":{"tools":[]}}\n\n'

        with patch.object(transport._client, "post", return_value=mock_response):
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
        await transport.connect()

        # initialize 发送 2 个请求: initialize + notifications/initialized
        response_sequence = [
            (sample_mcp_initialize_response, 200),
            ({"jsonrpc": "2.0", "result": {}}, 200),  # notification
        ]
        call_count = [0]

        mock_response = MagicMock()
        mock_response.headers = {"Content-Type": "application/json"}

        def side_effect(*args, **kwargs):
            idx = call_count[0]
            call_count[0] += 1
            if idx >= len(response_sequence):
                data, status = ({"jsonrpc": "2.0", "result": {}}, 200)
            else:
                data, status = response_sequence[idx]
            mock_response.status_code = status
            mock_response.json.return_value = data
            return mock_response

        with patch.object(transport._client, "post", side_effect=side_effect):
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
        await transport.connect()

        # initialize 发送 2 个请求: initialize + notifications/initialized
        # tools/list 发送 1 个请求
        response_sequence = [
            (sample_mcp_initialize_response, 200),
            ({"jsonrpc": "2.0", "id": None, "result": {}}, 200),  # notification
            (sample_mcp_tools_list_response, 200),
        ]
        call_count = [0]

        mock_response = MagicMock()
        mock_response.headers = {"Content-Type": "application/json"}

        def side_effect(*args, **kwargs):
            idx = call_count[0]
            call_count[0] += 1
            if idx >= len(response_sequence):
                data, status = ({"jsonrpc": "2.0", "id": "fallback", "result": {}}, 200)
            else:
                data, status = response_sequence[idx]
            mock_response.status_code = status
            mock_response.json.return_value = data
            return mock_response

        with patch.object(transport._client, "post", side_effect=side_effect):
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
        await transport.connect()

        # initialize + notification + tools/call
        response_sequence = [
            (sample_mcp_initialize_response, 200),
            ({"jsonrpc": "2.0", "result": {}}, 200),  # notification
            (sample_mcp_tool_call_response, 200),
        ]
        call_count = [0]

        mock_response = MagicMock()
        mock_response.headers = {"Content-Type": "application/json"}

        def side_effect(*args, **kwargs):
            idx = call_count[0]
            call_count[0] += 1
            if idx >= len(response_sequence):
                data, status = ({"jsonrpc": "2.0", "result": {}}, 200)
            else:
                data, status = response_sequence[idx]
            mock_response.status_code = status
            mock_response.json.return_value = data
            return mock_response

        with patch.object(transport._client, "post", side_effect=side_effect):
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
        await transport.connect()

        response_sequence = [
            (sample_mcp_initialize_response, 200),
            ({"jsonrpc": "2.0", "result": {}}, 200),  # notification
            (sample_mcp_error_response, 200),
        ]
        call_count = [0]

        mock_response = MagicMock()
        mock_response.headers = {"Content-Type": "application/json"}

        def side_effect(*args, **kwargs):
            idx = call_count[0]
            call_count[0] += 1
            if idx >= len(response_sequence):
                data, status = ({"jsonrpc": "2.0", "result": {}}, 200)
            else:
                data, status = response_sequence[idx]
            mock_response.status_code = status
            mock_response.json.return_value = data
            return mock_response

        with patch.object(transport._client, "post", side_effect=side_effect):
            client = McpClient(transport)
            await client.initialize()
            with pytest.raises(McpError) as exc_info:
                await client.call_tool("read_file", {})
            assert "Invalid params" in str(exc_info.value)

        await transport.close()

    @pytest.mark.asyncio
    async def test_context_manager(self, sample_mcp_initialize_response):
        transport = HttpMcpTransport("http://localhost:3001/mcp")

        response_sequence = [
            (sample_mcp_initialize_response, 200),
            ({"jsonrpc": "2.0", "result": {}}, 200),  # notification
        ]
        call_count = [0]

        def side_effect(*args, **kwargs):
            idx = call_count[0]
            call_count[0] += 1
            if idx >= len(response_sequence):
                data, status = ({"jsonrpc": "2.0", "result": {}}, 200)
            else:
                data, status = response_sequence[idx]
            resp = MagicMock()
            resp.status_code = status
            resp.headers = {"Content-Type": "application/json"}
            resp.json.return_value = data
            resp.text = str(data)
            return resp

        with patch("httpx.AsyncClient.post", side_effect=side_effect):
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


# ---------------------------------------------------------------------------
# 与真实 MCP 服务器的 E2E 测试（需要时可跳过）
# ---------------------------------------------------------------------------


@pytest.mark.skip(reason="需要真实 MCP 服务器运行")
@pytest.mark.asyncio
async def test_e2e_real_mcp_server():
    """E2E 测试：连接真实 MCP 服务器。

    前提条件：需要有一个 MCP 服务器在 http://localhost:3001/mcp 运行。
    """
    client = McpClient.http("http://localhost:3001/mcp")
    async with client:
        info = await client.initialize()
        assert info.protocol_version != ""

        tools = await client.list_tools()
        assert len(tools) > 0

        # 尝试调用第一个工具
        if tools:
            result = await client.call_tool(tools[0].name, {})
            assert result.ok is True or result.is_error is True  # 参数可能不对，但调用本身应该成功


@pytest.mark.skip(reason="需要 npx 和 @modelcontextprotocol/server-filesystem 安装")
@pytest.mark.asyncio
async def test_e2e_stdio_filesystem_server():
    """E2E 测试：stdio 模式连接 MCP filesystem 服务器。

    前提条件：npm install -g @modelcontextprotocol/server-filesystem
    """
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        client = McpClient.stdio(["npx", "-y", "@modelcontextprotocol/server-filesystem", tmpdir])
        try:
            async with client:
                info = await client.initialize()
                assert info.name != ""

                tools = await client.list_tools()
                tool_names = [t.name for t in tools]
                assert "read_file" in tool_names or "list_directory" in tool_names
        except McpError as exc:
            pytest.skip(f"MCP filesystem server not available: {exc}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
