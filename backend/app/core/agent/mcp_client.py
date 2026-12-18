"""MCP (Model Context Protocol) JSON-RPC 2.0 client.

支持两种传输方式：
- HTTP (Streamable HTTP): 向 MCP 服务器端点发送 JSON-RPC 请求
- stdio: 通过子进程 stdin/stdout 与 MCP 服务器通信

实现 MCP 协议核心方法（10/FR-V2-1 已对齐 2026-07-28 修订版）：
- initialize: 协议协商入口——server/discover 探测成功进无状态模式，
  否则回退 2025-11-25 / 2025-06-18 握手
- tools/list: 发现服务器提供的工具列表（按服务端 ttlMs 缓存）
- tools/call: 调用指定工具（支持 MRTR input_required / inputResponses）
- ping: 健康检测
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import httpx

from app.config import settings
from app.libs.logging import get_logger
from app.libs.outbound_url import OutboundUrlError, request_with_response_limit, validate_outbound_url

# public scope 的进程内工具缓存：键 = 传输类型+端点/命令，值 = (到期时钟, 工具列表)
_PUBLIC_TOOLS_CACHE: dict[str, tuple[float, list[Any]]] = {}

logger = get_logger("agent.mcp_client")

# 2025-06-18 is the broadly supported Streamable HTTP revision. The server may
# negotiate an older compatible revision in its initialize response.
# 2026-07-28 (10/FR-V2-1)：无状态修订——删除握手与 session，请求经 _meta 携带版本；
# 客户端以 server/discover 探测对端能力后选择模式。
MCP_PROTOCOL_VERSION = "2025-11-25"
MCP_PROTOCOL_VERSION_LATEST = "2026-07-28"
SUPPORTED_PROTOCOL_VERSIONS = ("2026-07-28", "2025-11-25", "2025-06-18")
JSONRPC_VERSION = "2.0"
_MAX_HTTP_REDIRECTS = 5

# 协议模式（10/FR-V2-1）
MCP_MODE_LEGACY = "legacy"      # 2025-06-18 / 2025-11-25：initialize 握手 + session
MCP_MODE_STATELESS = "stateless"  # 2026-07-28：无握手，请求 _meta 携带版本

# public scope 的进程内工具缓存：键 = 传输类型+端点/命令，值 = (到期时钟, 工具列表)

_META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
_META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
_META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass
class McpToolInfo:
    """MCP 工具信息（来自 tools/list 响应）。"""

    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object", "properties": {}})
    title: str = ""
    output_schema: dict[str, Any] = field(default_factory=dict)
    annotations: dict[str, Any] = field(default_factory=dict)


@dataclass
class McpServerInfo:
    """MCP 服务器信息（来自 initialize 响应）。"""

    name: str = ""
    version: str = ""
    protocol_version: str = ""
    server_info: dict[str, Any] = field(default_factory=dict)
    capabilities: dict[str, Any] = field(default_factory=dict)


@dataclass
class McpToolResult:
    """MCP 工具调用结果。"""

    ok: bool
    content: list[dict[str, Any]] = field(default_factory=list)
    is_error: bool = False
    error_message: str = ""
    structured_content: dict[str, Any] = field(default_factory=dict)
    # 2026-07-28 MRTR（SEP-2322）：input_required 表示服务端还需要补充输入，
    # input_requests 携带所需的输入项；客户端带 inputResponses 重试同一请求。
    input_required: bool = False
    input_requests: list[dict[str, Any]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


def _build_request(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "jsonrpc": JSONRPC_VERSION,
        "id": uuid.uuid4().hex[:12],
        "method": method,
        "params": params or {},
    }


def _parse_response(response_data: dict[str, Any]) -> dict[str, Any]:
    """解析 JSON-RPC 响应，如果有 error 则抛出异常。"""
    if "error" in response_data:
        error = response_data["error"]
        msg = error.get("message", str(error))
        code = error.get("code", -1)
        raise McpError(f"MCP error [{code}]: {msg}", code=code, data=error.get("data"))
    return response_data.get("result", {})


class McpError(RuntimeError):
    """MCP 协议错误。"""

    def __init__(self, message: str, code: int = -1, data: Any = None):
        super().__init__(message)
        self.code = code
        self.data = data


# ---------------------------------------------------------------------------
# Abstract transport
# ---------------------------------------------------------------------------


class McpTransport:
    """MCP 传输层抽象基类。"""

    async def connect(self) -> None:
        raise NotImplementedError

    async def send(self, request: dict[str, Any], extra_headers: dict[str, str] | None = None) -> dict[str, Any]:
        raise NotImplementedError

    def set_stateless(self) -> None:
        """标记进入 2026-07-28 无状态模式（默认 no-op，HTTP 传输实现）。"""

    async def close(self) -> None:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# HTTP transport (Streamable HTTP)
# ---------------------------------------------------------------------------


class HttpMcpTransport(McpTransport):
    """HTTP (Streamable HTTP) 传输层。

    向 MCP 服务器端点发送 JSON-RPC POST 请求。
    支持可选的认证 headers。
    """

    def __init__(
        self,
        endpoint: str,
        headers: dict[str, str] | None = None,
        timeout_seconds: float = 60.0,
    ):
        self._endpoint = endpoint.rstrip("/")
        self._headers = dict(headers or {})
        if "Content-Type" not in self._headers:
            self._headers["Content-Type"] = "application/json"
        if "Accept" not in self._headers:
            self._headers["Accept"] = "application/json, text/event-stream"
        self._timeout = timeout_seconds
        self._client: httpx.AsyncClient | None = None
        self._session_id: str | None = None
        self._stateless = False

    def set_stateless(self) -> None:
        """进入 2026-07-28 无状态模式：不再发送/记录 Mcp-Session-Id。"""
        self._stateless = True
        self._session_id = None

    async def connect(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=self._timeout,
            follow_redirects=False,
            trust_env=False,
        )

    async def send(self, request: dict[str, Any], extra_headers: dict[str, str] | None = None) -> dict[str, Any]:
        if self._client is None:
            raise McpError("Transport not connected")

        headers = dict(self._headers)
        if not self._stateless:
            if self._session_id:
                headers["Mcp-Session-Id"] = self._session_id
            headers["MCP-Protocol-Version"] = MCP_PROTOCOL_VERSION
        if extra_headers:
            headers.update(extra_headers)

        logger.debug(
            "MCP HTTP request: endpoint=%s method=%s id=%s",
            self._endpoint,
            request.get("method"),
            request.get("id"),
        )

        try:
            current_endpoint = await validate_outbound_url(
                self._endpoint,
                allow_private_network=settings.integration_allow_private_network,
            )
            for redirect_count in range(_MAX_HTTP_REDIRECTS + 1):
                response = await request_with_response_limit(
                    self._client,
                    "POST",
                    current_endpoint,
                    max_bytes=settings.integration_max_response_bytes,
                    headers=headers,
                    json=request,
                )
                if not response.is_redirect:
                    break
                location = response.headers.get("location", "")
                if not location or redirect_count >= _MAX_HTTP_REDIRECTS:
                    raise McpError("MCP HTTP redirect limit exceeded or target missing")
                current_endpoint = await validate_outbound_url(
                    urljoin(str(response.url), location),
                    allow_private_network=settings.integration_allow_private_network,
                )
        except OutboundUrlError as exc:
            raise McpError(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise McpError(f"MCP HTTP timeout after {self._timeout}s: {self._endpoint}") from exc
        except httpx.RequestError as exc:
            raise McpError(f"MCP HTTP request failed: {exc}") from exc

        # 检查 Mcp-Session-Id header（无状态模式跳过）
        session_id = response.headers.get("Mcp-Session-Id")
        if session_id and not self._stateless:
            self._session_id = session_id

        if response.status_code >= 400:
            raise McpError(
                f"MCP HTTP error {response.status_code}: {response.text[:500]}",
                code=response.status_code,
            )

        # 处理 SSE 响应（某些 MCP 服务器返回 Server-Sent Events）
        content_type = response.headers.get("Content-Type", "")
        if "text/event-stream" in content_type:
            return self._parse_sse_response(response.text)

        try:
            return response.json()
        except json.JSONDecodeError:
            raise McpError(f"MCP response is not valid JSON: {response.text[:500]}")

    def _parse_sse_response(self, text: str) -> dict[str, Any]:
        """解析 SSE 格式响应，提取 JSON-RPC 数据。"""
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("data:"):
                data_str = line[5:].strip()
                if data_str:
                    try:
                        return json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
        # 尝试把整个文本解析为 JSON-RPC
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise McpError(f"MCP SSE response contains no valid JSON-RPC data: {text[:500]}")

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
        self._session_id = None


# ---------------------------------------------------------------------------
# stdio transport (subprocess-based)
# ---------------------------------------------------------------------------


class StdioMcpTransport(McpTransport):
    """stdio 传输层。

    启动 MCP 服务器子进程，通过 stdin/stdout 进行 JSON-RPC 通信。
    兼容 npm/npx/py/uvx 等启动方式。
    """

    # 默认超时（秒）
    DEFAULT_STARTUP_TIMEOUT = 30.0
    DEFAULT_REQUEST_TIMEOUT = 60.0

    def __init__(
        self,
        command: list[str],
        env: dict[str, str] | None = None,
        cwd: str | None = None,
        startup_timeout: float | None = None,
        request_timeout: float | None = None,
    ):
        self._command = command
        self._env = env
        self._cwd = cwd
        self._startup_timeout = startup_timeout or self.DEFAULT_STARTUP_TIMEOUT
        self._request_timeout = request_timeout or self.DEFAULT_REQUEST_TIMEOUT
        self._process: subprocess.Popen | None = None
        self._lock = asyncio.Lock()
        self._buffer = b""

    async def connect(self) -> None:
        """启动子进程并建立 stdio 通信。"""
        try:
            # 在 Windows 上使用适当的启动方式
            kwargs: dict[str, Any] = {
                "stdin": subprocess.PIPE,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "env": self._env,
                "cwd": self._cwd,
            }
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

            self._process = subprocess.Popen(
                self._command,
                **kwargs,
            )
            logger.info(
                "MCP stdio process started: pid=%d command=%s",
                self._process.pid,
                " ".join(self._command),
            )
        except FileNotFoundError as exc:
            raise McpError(
                f"MCP command not found: {self._command[0]}. "
                f"Please install it first (e.g. npm install -g {self._command[0]})"
            ) from exc
        except Exception as exc:
            raise McpError(f"MCP stdio process failed to start: {exc}") from exc

    async def send(self, request: dict[str, Any], extra_headers: dict[str, str] | None = None) -> dict[str, Any]:
        if self._process is None or self._process.stdin is None or self._process.stdout is None:
            raise McpError("Transport not connected")

        async with self._lock:
            try:
                # 发送 JSON-RPC 请求
                payload = (json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8")
                self._process.stdin.write(payload)
                self._process.stdin.flush()

                # 读取响应（以换行分隔的 JSON）
                response_str = await asyncio.wait_for(
                    self._read_line(),
                    timeout=self._request_timeout,
                )
                if not response_str:
                    # 检查进程是否已经退出
                    if self._process.poll() is not None:
                        stderr_output = ""
                        if self._process.stderr:
                            stderr_output = self._process.stderr.read().decode("utf-8", errors="replace")
                        raise McpError(
                            f"MCP process exited with code {self._process.returncode}: {stderr_output[:500]}"
                        )
                    raise McpError("MCP stdio: empty response from server")

                response_data = json.loads(response_str)
                return response_data

            except asyncio.TimeoutError:
                raise McpError(f"MCP stdio request timed out after {self._request_timeout}s")
            except BrokenPipeError:
                raise McpError("MCP stdio: broken pipe - server may have crashed")
            except json.JSONDecodeError as exc:
                raise McpError(f"MCP stdio response is not valid JSON: {exc}")

    async def _read_line(self) -> str:
        """从 stdout 读取一行 JSON。"""
        loop = asyncio.get_event_loop()
        assert self._process is not None and self._process.stdout is not None

        while True:
            # 检查 buffer 中是否已有完整行
            if b"\n" in self._buffer:
                line, self._buffer = self._buffer.split(b"\n", 1)
                return line.decode("utf-8", errors="replace").strip()

            # 读取更多数据
            try:
                chunk = await loop.run_in_executor(
                    None, lambda: self._process.stdout.read(4096) if self._process and self._process.stdout else None
                )
            except Exception:
                chunk = None

            if chunk is None:
                # 进程已关闭 stdout
                if self._buffer:
                    remaining = self._buffer.decode("utf-8", errors="replace").strip()
                    self._buffer = b""
                    return remaining
                return ""

            if not chunk:
                # EOF
                if self._buffer:
                    remaining = self._buffer.decode("utf-8", errors="replace").strip()
                    self._buffer = b""
                    return remaining
                return ""

            self._buffer += chunk

    async def close(self) -> None:
        if self._process:
            try:
                if self._process.stdin:
                    self._process.stdin.close()
                if self._process.stdout:
                    self._process.stdout.close()
                if self._process.stderr:
                    self._process.stderr.close()
            except Exception:
                pass
            try:
                self._process.terminate()
                try:
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                    self._process.wait()
            except Exception:
                try:
                    self._process.kill()
                except Exception:
                    pass
            self._process = None
            self._buffer = b""


# ---------------------------------------------------------------------------
# MCP Client
# ---------------------------------------------------------------------------


class McpClient:
    """MCP JSON-RPC 2.0 客户端。

    支持 HTTP 和 stdio 两种传输方式。initialize() 现在是协议协商入口（10/FR-V2-1）：

    1. 先发送 ``server/discover`` 探测——2026-07-28 修订版的 服务端必须实现该 RPC，
       探测成功即进入**无状态模式**（无握手、无 session，请求经 ``_meta`` 携带版本）。
    2. 探测失败（method not found 等）回退到 2025-11-25/2025-06-18 的
       initialize 握手模式，行为与历史版本完全一致。

    用法:
        # HTTP 模式
        client = McpClient.http(endpoint="http://localhost:3001/mcp", headers={"Authorization": "Bearer x"})
        async with client:
            info = await client.initialize()
            tools = await client.list_tools()
            result = await client.call_tool("my_tool", {"param": "value"})

        # stdio 模式
        client = McpClient.stdio(command=["npx", "-y", "@modelcontextprotocol/server-filesystem", "/path"])
        async with client:
            info = await client.initialize()
            tools = await client.list_tools()
    """

    def __init__(self, transport: McpTransport):
        self._transport = transport
        self._initialized = False
        self._server_info: McpServerInfo | None = None
        self._mode: str = MCP_MODE_LEGACY
        self._protocol_version: str = MCP_PROTOCOL_VERSION
        self._client_info: dict[str, Any] = {"name": "qianzhi", "version": "1.0.0"}
        # tools/list 缓存：(到期单调时钟, 工具列表)。仅当服务端给出 ttlMs 时启用。
        self._tools_cache_expires_at: float = 0.0
        self._tools_cache: list[McpToolInfo] | None = None

    @classmethod
    def http(
        cls,
        endpoint: str,
        headers: dict[str, str] | None = None,
        timeout_seconds: float = 60.0,
    ) -> "McpClient":
        """创建 HTTP 模式的 MCP 客户端。"""
        return cls(HttpMcpTransport(endpoint, headers=headers, timeout_seconds=timeout_seconds))

    @classmethod
    def stdio(
        cls,
        command: list[str],
        env: dict[str, str] | None = None,
        cwd: str | None = None,
    ) -> "McpClient":
        """创建 stdio 模式的 MCP 客户端。"""
        return cls(StdioMcpTransport(command, env=env, cwd=cwd))

    @property
    def server_info(self) -> McpServerInfo | None:
        return self._server_info

    async def connect(self) -> None:
        """建立传输连接。"""
        await self._transport.connect()

    async def initialize(
        self,
        client_name: str = "qianzhi",
        client_version: str = "1.0.0",
    ) -> McpServerInfo:
        """协议协商入口：探测 server/discover，新版进无状态模式，旧版回退握手。"""
        self._client_info = {"name": client_name, "version": client_version}

        discover_result: dict[str, Any] | None = None
        try:
            # 探测请求无条件带 Mcp-Method 头：新版服务端要求每个 POST 都有，
            # 旧版服务端会忽略未知头；_meta 此时带不了（版本尚未协商）。
            request = _build_request("server/discover", {})
            raw = await self._transport.send(request, extra_headers={"Mcp-Method": "server/discover"})
            result = _parse_response(raw)
            if isinstance(result, dict) and (
                result.get("protocolVersions")
                or result.get("protocolVersion")
                or result.get("capabilities")
                or result.get("serverInfo")
            ):
                discover_result = result
        except McpError as exc:
            if exc.code == -32601:
                # 旧版服务端不认识 server/discover → 走 initialize 握手
                discover_result = None
            else:
                raise

        if discover_result is not None:
            return self._enter_stateless_mode(discover_result)
        return await self._legacy_initialize()

    def _enter_stateless_mode(self, discover_result: dict[str, Any]) -> McpServerInfo:
        """2026-07-28 无状态模式：无握手，请求 _meta 携带版本与能力。"""
        versions = discover_result.get("protocolVersions")
        if not isinstance(versions, list) or not versions:
            single = str(discover_result.get("protocolVersion") or MCP_PROTOCOL_VERSION_LATEST)
            versions = [single]
        chosen = next((v for v in SUPPORTED_PROTOCOL_VERSIONS if v in versions), versions[0])

        self._mode = MCP_MODE_STATELESS
        self._protocol_version = str(chosen)
        self._transport.set_stateless()

        server_info_raw = discover_result.get("serverInfo") or {}
        if not isinstance(server_info_raw, dict):
            server_info_raw = {}
        self._server_info = McpServerInfo(
            name=str(server_info_raw.get("name") or ""),
            version=str(server_info_raw.get("version") or ""),
            protocol_version=self._protocol_version,
            server_info=server_info_raw,
            capabilities=discover_result.get("capabilities") or {},
        )
        self._initialized = True
        logger.info(
            "MCP negotiated (stateless): server=%s protocol=%s versions=%s",
            self._server_info.name,
            self._protocol_version,
            versions,
        )
        return self._server_info

    async def _legacy_initialize(self) -> McpServerInfo:
        """2025-11-25 / 2025-06-18 握手模式（历史行为不变）。"""
        result = await self._send(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {},
                },
                "clientInfo": self._client_info,
            },
        )

        self._mode = MCP_MODE_LEGACY
        self._protocol_version = str(result.get("protocolVersion") or MCP_PROTOCOL_VERSION)
        self._server_info = McpServerInfo(
            name=result.get("serverInfo", {}).get("name", ""),
            version=result.get("serverInfo", {}).get("version", ""),
            protocol_version=self._protocol_version,
            server_info=result.get("serverInfo", {}),
            capabilities=result.get("capabilities", {}),
        )

        # 发送 initialized 通知
        await self._send_notification("notifications/initialized", {})
        self._initialized = True

        logger.info(
            "MCP initialized (legacy): server=%s version=%s protocol=%s",
            self._server_info.name,
            self._server_info.version,
            self._server_info.protocol_version,
        )
        return self._server_info

    async def list_tools(self) -> list[McpToolInfo]:
        """发现服务器提供的所有工具。

        2026-07-28 起服务端在 tools/list 结果中给出 ttlMs（新鲜度提示）与
        cacheScope（public/private）；有 ttlMs 时客户端应缓存以减少轮询
        （SEP-2549，规范原文明确目的是提升提示缓存命中率）。public 结果在
        进程内按端点共享，private 仅本实例内缓存。无 ttlMs（旧协议）不缓存。
        """
        now = time.monotonic()
        key = self._cache_key()
        cached = _PUBLIC_TOOLS_CACHE.get(key)
        if cached and cached[0] > now:
            return list(cached[1])
        if self._tools_cache and self._tools_cache_expires_at > now:
            return list(self._tools_cache)

        tools_data: list[dict[str, Any]] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()
        last_result: dict[str, Any] = {}
        while True:
            params = {"cursor": cursor} if cursor else {}
            result = await self._send("tools/list", params)
            last_result = result
            tools_data.extend(result.get("tools", []))
            next_cursor = result.get("nextCursor")
            if not next_cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = next_cursor

        tools = [
            McpToolInfo(
                name=tool.get("name", ""),
                title=tool.get("title", "") or (tool.get("annotations") or {}).get("title", ""),
                description=tool.get("description", ""),
                input_schema=tool.get("inputSchema", {"type": "object", "properties": {}}),
                output_schema=tool.get("outputSchema", {}),
                annotations=tool.get("annotations", {}),
            )
            for tool in tools_data
        ]

        raw_ttl = last_result.get("ttlMs")
        if isinstance(raw_ttl, (int, float)) and raw_ttl > 0:
            ttl_ms = int(raw_ttl)
            scope = str(last_result.get("cacheScope") or "private")
            expires_at = now + ttl_ms / 1000
            if scope == "public":
                _PUBLIC_TOOLS_CACHE[self._cache_key()] = (expires_at, list(tools))
            else:
                self._tools_cache_expires_at = expires_at
                self._tools_cache = list(tools)
        return tools

    def _cache_key(self) -> str:
        """进程内共享缓存键：HTTP 按端点，stdio 按启动命令。"""
        endpoint = getattr(self._transport, "_endpoint", None)
        if endpoint:
            return f"{type(self._transport).__name__}:{endpoint}"
        command = tuple(getattr(self._transport, "_command", ()) or ())
        return f"{type(self._transport).__name__}:{command}"

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        input_responses: dict[str, Any] | None = None,
    ) -> McpToolResult:
        """调用 MCP 工具。

        MRTR（SEP-2322）：服务端返回 ``resultType: "input_required"`` 表示
        还需要补充输入；客户端带着 ``inputResponses`` 重试同一请求即可继续。
        本方法通过 ``input_responses`` 参数支持该重试。
        """
        params: dict[str, Any] = {
            "name": tool_name,
            "arguments": arguments or {},
        }
        if input_responses is not None:
            params["inputResponses"] = input_responses
        result = await self._send("tools/call", params)

        # 2026-07-28：结果必须带 resultType；旧协议服务端缺省视为 complete
        result_type = str(result.get("resultType") or "complete")
        if result_type == "input_required":
            input_requests = result.get("inputRequests")
            if not isinstance(input_requests, list):
                input_requests = []
            return McpToolResult(
                ok=True,
                content=result.get("content", []),
                is_error=False,
                error_message="",
                structured_content=result.get("structuredContent", {}),
                input_required=True,
                input_requests=input_requests,
            )

        return McpToolResult(
            ok=not result.get("isError", False),
            content=result.get("content", []),
            is_error=result.get("isError", False),
            error_message="",
            structured_content=result.get("structuredContent", {}),
        )

    async def ping(self) -> bool:
        """健康检测。

        2026-07-28 删除了协议级 ping（SEP-2575）；无状态模式改用
        server/discover 探测。旧协议保持原行为。
        """
        if self._mode == MCP_MODE_STATELESS:
            try:
                await self._send("server/discover", {})
                return True
            except McpError:
                return False
        try:
            await self._send("ping", {})
            return True
        except McpError:
            return False

    async def close(self) -> None:
        """关闭连接。"""
        await self._transport.close()
        self._initialized = False

    async def _send(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """发送 JSON-RPC 请求并解析响应。"""
        request = _build_request(method, params)
        extra_headers: dict[str, str] | None = None
        if self._mode == MCP_MODE_STATELESS:
            # 2026-07-28：每个请求经 _meta 携带协议版本与客户端身份（SEP-2575）；
            # HTTP POST 要求标准请求头 Mcp-Method / Mcp-Name（SEP-2243）。
            params_meta = request.setdefault("params", {}).setdefault("_meta", {})
            params_meta[_META_PROTOCOL_VERSION] = self._protocol_version
            params_meta[_META_CLIENT_CAPABILITIES] = {"tools": {}}
            params_meta[_META_CLIENT_INFO] = self._client_info
            extra_headers = {"Mcp-Method": method}
            if self._server_info and self._server_info.name:
                extra_headers["Mcp-Name"] = self._server_info.name
        response = await self._transport.send(request, extra_headers=extra_headers)
        return _parse_response(response)

    async def _send_notification(self, method: str, params: dict[str, Any]) -> None:
        """发送 JSON-RPC 通知（无需响应）。"""
        notification = {
            "jsonrpc": JSONRPC_VERSION,
            "method": method,
            "params": params or {},
        }
        try:
            await self._transport.send(notification)
        except Exception:
            # 通知失败不报错
            pass

    async def __aenter__(self) -> "McpClient":
        await self.connect()
        await self.initialize()
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()


# ---------------------------------------------------------------------------
# Tool discovery helper
# ---------------------------------------------------------------------------


async def discover_mcp_tools(
    endpoint: str | None = None,
    command: list[str] | None = None,
    headers: dict[str, str] | None = None,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
) -> tuple[McpServerInfo, list[McpToolInfo]]:
    """连接到 MCP 服务器并发现所有可用工具。

    Args:
        endpoint: HTTP 端点 URL（HTTP 模式）
        command: 启动命令列表（stdio 模式）
        headers: HTTP 请求头（HTTP 模式）
        env: 环境变量（stdio 模式）
        cwd: 工作目录（stdio 模式）

    Returns:
        (server_info, tools) 元组
    """
    if endpoint:
        client = McpClient.http(endpoint, headers=headers)
    elif command:
        # 纵深防御: 即使调用方漏掉门禁, 这里也拒绝 stdio spawn。
        from app.config import settings

        if not settings.mcp_stdio_enabled:
            raise ValueError("服务端 MCP stdio 默认关闭，请由部署者显式启用")
        client = McpClient.stdio(command, env=env, cwd=cwd)
    else:
        raise ValueError("Must provide either endpoint or command")

    try:
        await client.connect()
        info = await client.initialize()
        tools = await client.list_tools()
        logger.info(
            "MCP discovery: server=%s tools=%d",
            info.name,
            len(tools),
        )
        return info, tools
    finally:
        await client.close()
