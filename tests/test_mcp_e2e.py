"""MCP 端到端测试。

测试真实 MCP 服务器的连接、工具发现和调用。

运行:
    # 跳过 E2E 测试（默认）
    cd backend
    python -m pytest ../tests/test_mcp_e2e.py -v

    # 运行 E2E 测试（需要真实 MCP 服务器）
    cd backend
    python -m pytest ../tests/test_mcp_e2e.py -v -m "e2e" --run-e2e

    # 单独测试 HTTP MCP 服务器
    MCP_HTTP_ENDPOINT=http://localhost:3001/mcp python -m pytest ../tests/test_mcp_e2e.py -v -m e2e

    # 单独测试 stdio MCP 服务器
    python -m pytest ../tests/test_mcp_e2e.py -v -m e2e
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# 确保 backend 在 Python path 中
backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.core.agent.mcp_client import (
    McpClient,
    McpError,
    McpToolInfo,
    discover_mcp_tools,
)


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------

# 从环境变量读取 MCP 服务器配置
MCP_HTTP_ENDPOINT = os.environ.get("MCP_HTTP_ENDPOINT", "")
MCP_HTTP_HEADERS = os.environ.get("MCP_HTTP_HEADERS", "{}")
MCP_STDIO_COMMAND = os.environ.get("MCP_STDIO_COMMAND", "")


def pytest_addoption(parser):
    parser.addoption(
        "--run-e2e",
        action="store_true",
        default=False,
        help="Run E2E tests against real MCP servers",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "e2e: mark test as end-to-end (requires real MCP server)")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-e2e"):
        return
    skip_e2e = pytest.mark.skip(reason="需要 --run-e2e 选项和真实 MCP 服务器")
    for item in items:
        if "e2e" in item.keywords:
            item.add_marker(skip_e2e)


# ---------------------------------------------------------------------------
# E2E: HTTP MCP 服务器
# ---------------------------------------------------------------------------

@pytest.mark.e2e
class TestHttpMcpE2E:
    """HTTP MCP 服务器 E2E 测试。"""

    @pytest.mark.asyncio
    async def test_connect_and_initialize(self):
        """测试连接和初始化 HTTP MCP 服务器。"""
        if not MCP_HTTP_ENDPOINT:
            pytest.skip("MCP_HTTP_ENDPOINT 未设置")

        client = McpClient.http(MCP_HTTP_ENDPOINT)
        try:
            async with client:
                info = client.server_info
                assert info is not None
                assert info.protocol_version != ""
                print(f"\n✓ Connected to: {info.name} v{info.version}")
                print(f"  Protocol: {info.protocol_version}")
                print(f"  Capabilities: {list(info.capabilities.keys())}")
        except McpError as exc:
            pytest.fail(f"Failed to connect: {exc}")

    @pytest.mark.asyncio
    async def test_discover_tools(self):
        """测试发现 HTTP MCP 服务器的工具列表。"""
        if not MCP_HTTP_ENDPOINT:
            pytest.skip("MCP_HTTP_ENDPOINT 未设置")

        import json
        headers = json.loads(MCP_HTTP_HEADERS) if MCP_HTTP_HEADERS else None

        info, tools = await discover_mcp_tools(endpoint=MCP_HTTP_ENDPOINT, headers=headers)
        assert info.name != ""
        print(f"\n✓ Server: {info.name} v{info.version}")
        print(f"  Tools found: {len(tools)}")
        for tool in tools:
            print(f"  - {tool.name}: {tool.description[:80]}")

    @pytest.mark.asyncio
    async def test_call_tool(self):
        """测试调用 HTTP MCP 服务器的工具。"""
        if not MCP_HTTP_ENDPOINT:
            pytest.skip("MCP_HTTP_ENDPOINT 未设置")

        import json
        headers = json.loads(MCP_HTTP_HEADERS) if MCP_HTTP_HEADERS else None

        client = McpClient.http(MCP_HTTP_ENDPOINT, headers=headers)
        try:
            async with client:
                tools = await client.list_tools()
                if not tools:
                    pytest.skip("No tools available")

                # 选择一个无参数或参数简单的工具
                tool = tools[0]
                for t in tools:
                    required = t.input_schema.get("required", [])
                    if not required:
                        tool = t
                        break

                print(f"\n✓ Calling tool: {tool.name}")
                result = await client.call_tool(tool.name, {})
                print(f"  OK: {result.ok}")
                print(f"  Content items: {len(result.content)}")
                if result.content:
                    print(f"  First content type: {result.content[0].get('type', 'unknown')}")
        except McpError as exc:
            pytest.fail(f"Failed: {exc}")

    @pytest.mark.asyncio
    async def test_ping(self):
        """测试心跳检测。"""
        if not MCP_HTTP_ENDPOINT:
            pytest.skip("MCP_HTTP_ENDPOINT 未设置")

        client = McpClient.http(MCP_HTTP_ENDPOINT)
        try:
            async with client:
                alive = await client.ping()
                print(f"\n✓ Ping: {'alive' if alive else 'no response'}")
        except McpError:
            pytest.skip("Ping not supported by this server")


# ---------------------------------------------------------------------------
# E2E: stdio MCP 服务器
# ---------------------------------------------------------------------------

@pytest.mark.e2e
class TestStdioMcpE2E:
    """stdio MCP 服务器 E2E 测试。"""

    @pytest.mark.asyncio
    async def test_connect_filesystem_server(self):
        """测试连接 MCP filesystem 服务器（stdio）。"""
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            client = McpClient.stdio([
                "npx", "-y",
                "@modelcontextprotocol/server-filesystem",
                tmpdir,
            ])
            try:
                async with client:
                    info = client.server_info
                    assert info is not None
                    print(f"\n✓ Connected to filesystem server: {info.name} v{info.version}")
            except McpError as exc:
                if "not found" in str(exc).lower():
                    pytest.skip("npx not available - install Node.js first")
                pytest.fail(f"Failed: {exc}")

    @pytest.mark.asyncio
    async def test_discover_filesystem_tools(self):
        """测试发现 filesystem 服务器的工具列表。"""
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            info, tools = await discover_mcp_tools(command=[
                "npx", "-y",
                "@modelcontextprotocol/server-filesystem",
                tmpdir,
            ])
            assert info.name != ""
            tool_names = [t.name for t in tools]
            print(f"\n✓ Filesystem server: {info.name}")
            print(f"  Tools: {', '.join(tool_names)}")

            # 验证标准 filesystem 工具
            expected_tools = {"read_file", "write_file", "list_directory", "create_directory"}
            found = expected_tools & set(tool_names)
            print(f"  Standard tools found: {found}")
            assert len(found) > 0, f"Expected at least one of {expected_tools}, got {tool_names}"

    @pytest.mark.asyncio
    async def test_call_filesystem_tool(self):
        """测试调用 filesystem 服务器的工具。"""
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            client = McpClient.stdio([
                "npx", "-y",
                "@modelcontextprotocol/server-filesystem",
                tmpdir,
            ])
            try:
                async with client:
                    tools = await client.list_tools()
                    tool_map = {t.name: t for t in tools}

                    # 测试 list_directory
                    if "list_directory" in tool_map:
                        print("\n✓ Testing list_directory...")
                        result = await client.call_tool("list_directory", {"path": tmpdir})
                        print(f"  OK: {result.ok}")
                        print(f"  Content: {result.content}")
                        assert result.ok is True

                    # 测试 write_file + read_file
                    if "write_file" in tool_map and "read_file" in tool_map:
                        test_file = str(Path(tmpdir) / "test.txt")
                        print(f"\n✓ Testing write_file → read_file...")
                        write_result = await client.call_tool("write_file", {
                            "path": test_file,
                            "content": "Hello from MCP test!",
                        })
                        print(f"  Write OK: {write_result.ok}")

                        read_result = await client.call_tool("read_file", {"path": test_file})
                        print(f"  Read OK: {read_result.ok}")
                        if read_result.content:
                            text = read_result.content[0].get("text", "")
                            assert "Hello from MCP test" in text
                            print(f"  Content: {text}")
            except McpError as exc:
                if "not found" in str(exc).lower():
                    pytest.skip("npx not available")
                pytest.fail(f"Failed: {exc}")

    @pytest.mark.asyncio
    async def test_connect_github_server(self):
        """测试连接 MCP GitHub 服务器（stdio）。

        需要: GITHUB_PERSONAL_ACCESS_TOKEN 环境变量
        """
        github_token = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")
        if not github_token:
            pytest.skip("GITHUB_PERSONAL_ACCESS_TOKEN 未设置")

        client = McpClient.stdio(
            ["npx", "-y", "@modelcontextprotocol/server-github"],
            env={**os.environ, "GITHUB_PERSONAL_ACCESS_TOKEN": github_token},
        )
        try:
            async with client:
                info = client.server_info
                assert info is not None
                print(f"\n✓ Connected to GitHub server: {info.name}")

                tools = await client.list_tools()
                tool_names = [t.name for t in tools]
                print(f"  Tools ({len(tools)}): {', '.join(tool_names[:5])}...")
        except McpError as exc:
            if "not found" in str(exc).lower():
                pytest.skip("npx not available")
            pytest.fail(f"Failed: {exc}")

    @pytest.mark.asyncio
    async def test_connect_custom_stdio_server(self):
        """测试连接自定义 stdio MCP 服务器。

        通过 MCP_STDIO_COMMAND 环境变量指定命令。
        格式: python:/path/to/server.py 或 node:/path/to/server.js
        """
        if not MCP_STDIO_COMMAND:
            pytest.skip("MCP_STDIO_COMMAND 未设置")

        parts = MCP_STDIO_COMMAND.split(":", 1)
        if len(parts) == 2:
            runtime, script = parts
            command = [runtime, script]
        else:
            command = MCP_STDIO_COMMAND.split()

        client = McpClient.stdio(command)
        try:
            async with client:
                info = client.server_info
                assert info is not None
                print(f"\n✓ Connected to custom server: {info.name} v{info.version}")

                tools = await client.list_tools()
                print(f"  Tools: {len(tools)}")
                for tool in tools:
                    print(f"  - {tool.name}: {tool.description[:80]}")
        except McpError as exc:
            pytest.fail(f"Failed: {exc}")


# ---------------------------------------------------------------------------
# 快速自检（无需外部服务器）
# ---------------------------------------------------------------------------

class TestMcpSelfCheck:
    """本地自检，无需外部 MCP 服务器。"""

    def test_mcp_client_imports(self):
        """验证所有 MCP 客户端模块可以正常导入。"""
        from app.core.agent.mcp_client import (
            JSONRPC_VERSION,
            MCP_PROTOCOL_VERSION,
            HttpMcpTransport,
            McpClient,
            McpError,
            McpToolInfo,
            McpToolResult,
            StdioMcpTransport,
            _build_request,
            _parse_response,
            discover_mcp_tools,
        )
        assert JSONRPC_VERSION == "2.0"
        assert MCP_PROTOCOL_VERSION == "2025-06-18"

    def test_mcp_executor_imports(self):
        """验证 MCP executor 模块可以正常导入。"""
        from app.core.agent.dynamic_tools.executors.mcp_executor import (
            execute_mcp_tool,
            discover_and_register_mcp_tools,
            _extract_arguments,
            _extract_text_content,
        )
        assert execute_mcp_tool is not None

    def test_skill_executor_imports(self):
        """验证 Skill executor 模块可以正常导入。"""
        from app.core.agent.dynamic_tools.executors.skill_executor import (
            execute_skill_tool,
            parse_frontmatter,
            apply_skill_params,
            extract_skill_params,
        )
        assert execute_skill_tool is not None

    def test_mcp_discovery_api_exists(self):
        """验证 MCP 发现 API 端点存在。"""
        from app.api.v1.agent_registry import discover_mcp_tools
        assert discover_mcp_tools is not None

    @pytest.mark.asyncio
    async def test_execute_mcp_tool_legacy_mode(self):
        """验证 MCP executor 直连模式（legacy）可以正常执行。"""
        from app.core.agent.dynamic_tools.executors.mcp_executor import execute_mcp_tool

        result = await execute_mcp_tool(
            "test_tool",
            {
                "endpoint": "http://localhost:9999/mcp",
                "toolName": "test",
                "useMcpProtocol": False,  # 强制直连模式
            },
            {"arg1": "value1"},
        )
        # 直连模式会尝试连接，但端口不存在
        assert result.ok is False
        assert "MCP" in result.summary

    @pytest.mark.asyncio
    async def test_execute_skill_tool_basic(self):
        """验证 Skill executor 基本功能。"""
        from app.core.agent.dynamic_tools.executors.skill_executor import execute_skill_tool

        result = await execute_skill_tool(
            "test",
            {"content": "Hello {{name}}"},
            {"name": "World"},
        )
        assert result.ok is True
        assert "Hello World" in result.data["content"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
