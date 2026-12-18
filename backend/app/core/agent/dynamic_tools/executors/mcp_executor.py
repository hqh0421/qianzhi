"""MCP 工具执行器。

支持两种调用模式：
1. 直连模式（legacy）: 直接 HTTP POST 到 MCP 服务器端点
2. 协议模式: 使用 JSON-RPC 2.0 MCP 客户端

同时支持 HTTP (Streamable HTTP) 和 stdio 两种传输方式。
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from urllib.parse import urljoin

import httpx

from app.config import settings
from app.core.agent.mcp_client import (
    McpClient,
    McpError,
    McpToolResult,
)
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.libs.logging import get_logger
from app.libs.outbound_url import request_with_response_limit, validate_outbound_url

logger = get_logger("agent.dynamic_tools.mcp")

_MAX_REDIRECTS = 5

_MCP_CONTEXT_KEYS = (
    "workspaceId",
    "workspace_id",
    "workflowId",
    "workflow_id",
    "conversationId",
    "conversation_id",
    "userId",
    "user_id",
)

_SENSITIVE_RENDER_HEADER_NAMES = frozenset({"authorization", "proxy-authorization"})
_CALLER_CONTEXT_HEADER_WORKSPACE = "X-Qianzhi-Workspace-Id"
_CALLER_CONTEXT_HEADER_ACTOR = "X-Qianzhi-Actor-Id"
_FORBIDDEN_CALLER_HEADERS = frozenset({"x-qianzhi-workspace-id", "x-qianzhi-actor-id"})
_trusted_caller_context: ContextVar[dict[str, str] | None] = ContextVar("trusted_caller_context", default=None)


@contextmanager
def trusted_caller_scope(*, workspace_id: str | None = None, actor_id: str | None = None):
    """Bind server-trusted caller identity for downstream MCP calls within this async task."""
    ctx: dict[str, str] = {}
    if workspace_id:
        ctx["workspace_id"] = str(workspace_id)
    if actor_id:
        ctx["actor_id"] = str(actor_id)
    token = _trusted_caller_context.set(ctx or None)
    try:
        yield
    finally:
        _trusted_caller_context.reset(token)


def _render_headers_safely(raw_headers: dict[str, Any] | Any, payload: dict[str, Any]) -> dict[str, str]:
    if not isinstance(raw_headers, dict):
        return {}
    rendered: dict[str, str] = {}
    for raw_key, raw_val in raw_headers.items():
        key = str(raw_key)
        lowered = key.lower()
        if lowered in _FORBIDDEN_CALLER_HEADERS:
            continue
        if lowered in _SENSITIVE_RENDER_HEADER_NAMES or lowered.startswith("x-qianzhi-"):
            if raw_val is not None:
                rendered[key] = str(raw_val)
            continue
        value = _render_value(raw_val, payload)
        if value is not None:
            rendered[key] = str(value)
    return rendered


def _apply_trusted_caller_headers(
    headers: dict[str, Any],
    trusted_context: dict[str, str] | None,
) -> dict[str, str]:
    """Strip any untrusted caller headers and inject server-trusted workspace/actor context."""
    cleaned = {
        str(k): str(v)
        for k, v in (headers or {}).items()
        if str(k).lower() not in _FORBIDDEN_CALLER_HEADERS and v is not None
    }
    if not settings.mcp_propagate_caller_context:
        return cleaned
    merged: dict[str, str] = dict(_trusted_caller_context.get() or {})
    if trusted_context:
        for key, val in trusted_context.items():
            if val:
                merged[key] = str(val)
    if merged.get("workspace_id"):
        cleaned[_CALLER_CONTEXT_HEADER_WORKSPACE] = merged["workspace_id"]
    if merged.get("actor_id"):
        cleaned[_CALLER_CONTEXT_HEADER_ACTOR] = merged["actor_id"]
    return cleaned


def _render_value(value: Any, payload: dict[str, Any]) -> Any:
    """模板渲染：替换 {{key}} 占位符。"""
    if isinstance(value, str):
        rendered = value
        for key, item in payload.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", "" if item is None else str(item))
        return rendered
    if isinstance(value, list):
        return [_render_value(item, payload) for item in value]
    if isinstance(value, dict):
        return {str(key): _render_value(item, payload) for key, item in value.items()}
    return value


def first_non_empty(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = payload.get(key)
        if value not in (None, ""):
            return value
    return None


def parse_json_like(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return value
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return value


def _extract_arguments(tool_config: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """从 payload 中提取工具调用参数。"""
    arguments_field = str(tool_config.get("argumentsField") or "arguments")
    raw_arguments = payload.get(arguments_field)
    if raw_arguments not in (None, ""):
        parsed = parse_json_like(raw_arguments)
        if isinstance(parsed, dict):
            return parsed

    excluded = {
        arguments_field,
        "serverId",
        "server_id",
        "toolName",
        "tool_name",
        *_MCP_CONTEXT_KEYS,
    }
    return {key: value for key, value in payload.items() if key not in excluded}


# ---------------------------------------------------------------------------
# 协议模式执行（使用 MCP JSON-RPC 2.0 客户端）
# ---------------------------------------------------------------------------

async def _execute_via_mcp_protocol(
    tool_name: str,
    tool_config: dict[str, Any],
    payload: dict[str, Any],
    *,
    trusted_context: dict[str, str] | None = None,
) -> AgentToolExecutionResult:
    """使用 MCP JSON-RPC 2.0 协议调用工具。

    支持两种传输方式：
    - endpoint: HTTP (Streamable HTTP) 模式
    - command: stdio 模式（子进程）
    """
    resolved_tool_name = str(
        _render_value(
            tool_config.get("toolName") or first_non_empty(payload, "toolName", "tool_name") or tool_name,
            payload,
        )
    ).strip()

    if not resolved_tool_name:
        return AgentToolExecutionResult(
            ok=False,
            summary="MCP 工具缺少 toolName",
            errors=["config.toolName is required"],
        )

    arguments = _extract_arguments(tool_config, payload)

    # 确定传输方式
    endpoint = str(_render_value(tool_config.get("endpoint") or "", payload)).strip()
    command = tool_config.get("command")

    if endpoint:
        headers = _apply_trusted_caller_headers(
            _render_headers_safely(tool_config.get("headers") or {}, payload),
            trusted_context,
        )
        timeout = float(tool_config.get("timeoutSeconds") or 60)
        client = McpClient.http(endpoint, headers=headers, timeout_seconds=timeout)
    elif command and isinstance(command, list) and len(command) > 0:
        # 执行侧纵深防御: 即使历史数据里残留 config.command, 未显式启用也不 spawn。
        if not settings.mcp_stdio_enabled:
            return AgentToolExecutionResult(
                ok=False,
                summary="MCP stdio 已被部署侧禁用",
                errors=["mcp_stdio_enabled=false: config.command 不允许执行"],
            )
        env = tool_config.get("env")
        cwd = tool_config.get("cwd")
        client = McpClient.stdio(command, env=env, cwd=cwd)
    else:
        # 回退到直连模式
        return await _execute_direct_http(tool_name, tool_config, payload, trusted_context=trusted_context)

    try:
        async with client:
            await client.initialize()
            result: McpToolResult = await client.call_tool(resolved_tool_name, arguments)

            if result.ok:
                text_content = _extract_text_content(result.content)
                return AgentToolExecutionResult(
                    ok=True,
                    summary=_truncate(text_content, 200) or f"MCP {resolved_tool_name} 执行成功",
                    data={
                        "toolName": resolved_tool_name,
                        "output": text_content,
                        "content": result.content,
                    },
                )
            else:
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"MCP {resolved_tool_name} 返回错误",
                    data={
                        "toolName": resolved_tool_name,
                        "content": result.content,
                        "isError": result.is_error,
                    },
                    errors=[result.error_message or "MCP tool returned error"],
                )
    except McpError as exc:
        logger.exception("MCP protocol error: tool=%s", tool_name)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"MCP 协议错误: {str(exc)[:200]}",
            errors=[str(exc)],
        )
    except Exception as exc:
        logger.exception("MCP protocol execution failed: tool=%s", tool_name)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"MCP 执行失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )


# ---------------------------------------------------------------------------
# 直连模式（legacy: 兼容旧配置）
# ---------------------------------------------------------------------------

async def _execute_direct_http(
    tool_name: str,
    tool_config: dict[str, Any],
    payload: dict[str, Any],
    *,
    trusted_context: dict[str, str] | None = None,
) -> AgentToolExecutionResult:
    """直连 HTTP POST 模式（兼容旧版 MCP 配置）。"""
    endpoint = str(_render_value(tool_config.get("endpoint") or "", payload)).strip()
    if not endpoint:
        return AgentToolExecutionResult(
            ok=False,
            summary="动态 MCP 工具缺少 endpoint",
            errors=["config.endpoint is required"],
        )

    server_id = _render_value(
        tool_config.get("serverId") or first_non_empty(payload, "serverId", "server_id") or "",
        payload,
    )
    resolved_tool_name = str(
        _render_value(
            tool_config.get("toolName") or first_non_empty(payload, "toolName", "tool_name") or tool_name,
            payload,
        )
    ).strip()

    request_template = tool_config.get("requestTemplate")
    if isinstance(request_template, dict) and request_template:
        request_body = _render_value(request_template, payload)
    else:
        request_body = {
            "serverId": server_id,
            "toolName": resolved_tool_name,
            "arguments": _extract_arguments(tool_config, payload),
        }
        for key in _MCP_CONTEXT_KEYS:
            if payload.get(key) not in (None, ""):
                request_body[key] = payload.get(key)

    headers = _apply_trusted_caller_headers(
        _render_headers_safely(tool_config.get("headers") or {}, payload),
        trusted_context,
    )
    timeout_seconds = float(tool_config.get("timeoutSeconds") or 60)

    logger.info(
        "Execute MCP (direct HTTP): tool=%s endpoint=%s target=%s",
        tool_name, endpoint, resolved_tool_name,
    )

    try:
        current_endpoint = await validate_outbound_url(
            endpoint,
            allow_private_network=settings.integration_allow_private_network,
        )
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False, trust_env=False) as client:
            for redirect_count in range(_MAX_REDIRECTS + 1):
                response = await request_with_response_limit(
                    client,
                    "POST",
                    current_endpoint,
                    max_bytes=settings.integration_max_response_bytes,
                    headers=headers,
                    json=request_body,
                )
                if not response.is_redirect:
                    break
                location = response.headers.get("location", "")
                if not location or redirect_count >= _MAX_REDIRECTS:
                    raise ValueError("动态 MCP 工具重定向次数超限或缺少目标地址")
                current_endpoint = await validate_outbound_url(
                    urljoin(str(response.url), location),
                    allow_private_network=settings.integration_allow_private_network,
                )
        response_text = response.text
        try:
            response_data = response.json()
        except (json.JSONDecodeError, ValueError):
            response_data = response_text

        if isinstance(response_data, dict) and "success" in response_data:
            ok = bool(response_data.get("success"))
        else:
            ok = response.status_code < 400

        output = response_data
        if isinstance(response_data, dict):
            nested_data = response_data.get("data")
            if isinstance(nested_data, dict) and "output" in nested_data:
                output = nested_data.get("output")
            else:
                output = response_data.get("output", response_data)

        errors: list[str] = []
        if not ok:
            if isinstance(response_data, dict):
                error_message = response_data.get("error") or response_data.get("message")
                if error_message:
                    errors.append(str(error_message))
            if not errors:
                errors.append(response_text[:500] or "MCP call failed")

        return AgentToolExecutionResult(
            ok=ok,
            summary=f"MCP {resolved_tool_name} -> HTTP {response.status_code}",
            data={
                "status": response.status_code,
                "serverId": server_id,
                "toolName": resolved_tool_name,
                "output": output,
                "raw": response_data,
            },
            errors=errors,
        )
    except Exception as exc:
        logger.exception("MCP HTTP execution failed: tool=%s", tool_name)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"MCP 执行失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

async def execute_mcp_tool(
    tool_name: str,
    tool_config: dict[str, Any],
    payload: dict[str, Any],
    *,
    trusted_context: dict[str, str] | None = None,
) -> AgentToolExecutionResult:
    """执行 MCP 工具。

    优先使用 MCP JSON-RPC 2.0 协议模式（endpoint 或 command），
    如果都不可用则回退到直连 HTTP 模式（legacy）。
    """
    use_protocol = tool_config.get("useMcpProtocol", True)
    if use_protocol:
        try:
            return await _execute_via_mcp_protocol(
                tool_name,
                tool_config,
                payload,
                trusted_context=trusted_context,
            )
        except Exception:
            logger.warning(
                "MCP protocol mode failed, falling back to direct HTTP: tool=%s",
                tool_name,
            )
    return await _execute_direct_http(
        tool_name,
        tool_config,
        payload,
        trusted_context=trusted_context,
    )


# ---------------------------------------------------------------------------
# 工具发现
# ---------------------------------------------------------------------------

async def discover_and_register_mcp_tools(
    endpoint: str | None = None,
    command: list[str] | None = None,
    headers: dict[str, str] | None = None,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
) -> list[dict[str, Any]]:
    """连接到 MCP 服务器并发现所有可用工具。

    Returns:
        工具列表，每个包含 {name, description, inputSchema}
    """
    from app.core.agent.mcp_client import discover_mcp_tools

    info, tools = await discover_mcp_tools(
        endpoint=endpoint,
        command=command,
        headers=headers,
        env=env,
        cwd=cwd,
    )

    return [
        {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.input_schema,
        }
        for tool in tools
    ]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_text_content(content: list[dict[str, Any]]) -> str:
    """从 MCP content 列表中提取文本内容。"""
    texts = []
    for item in content:
        if item.get("type") == "text":
            texts.append(str(item.get("text", "")))
        elif item.get("type") == "resource":
            resource = item.get("resource", {})
            texts.append(str(resource.get("text", "")))
        else:
            texts.append(json.dumps(item, ensure_ascii=False))
    return "\n".join(texts)


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."
