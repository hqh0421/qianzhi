from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.agent.dynamic_tools.executors.common import first_non_empty, parse_json_like, render_value
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.dynamic_tools.mcp")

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


def _extract_arguments(tool_config: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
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


async def execute_mcp_tool(tool_name: str, tool_config: dict[str, Any], payload: dict[str, Any]) -> AgentToolExecutionResult:
    endpoint = str(render_value(tool_config.get("endpoint") or "", payload)).strip()
    if not endpoint:
        return AgentToolExecutionResult(
            ok=False,
            summary="动态 MCP 工具缺少 endpoint",
            errors=["config.endpoint is required"],
        )

    server_id = render_value(
        tool_config.get("serverId") or first_non_empty(payload, "serverId", "server_id") or "",
        payload,
    )
    resolved_tool_name = str(
        render_value(
            tool_config.get("toolName") or first_non_empty(payload, "toolName", "tool_name") or tool_name,
            payload,
        )
    ).strip()
    if not resolved_tool_name:
        return AgentToolExecutionResult(
            ok=False,
            summary="动态 MCP 工具缺少 toolName",
            errors=["config.toolName or payload.toolName is required"],
        )

    request_template = tool_config.get("requestTemplate")
    if isinstance(request_template, dict) and request_template:
        request_body = render_value(request_template, payload)
    else:
        request_body = {
            "serverId": server_id,
            "toolName": resolved_tool_name,
            "arguments": _extract_arguments(tool_config, payload),
        }
        for key in _MCP_CONTEXT_KEYS:
            if payload.get(key) not in (None, ""):
                request_body[key] = payload.get(key)

    headers = render_value(tool_config.get("headers") or {}, payload)
    timeout_seconds = float(tool_config.get("timeoutSeconds") or 60)

    logger.info(
        "Execute dynamic MCP tool: tool=%s endpoint=%s serverId=%s targetTool=%s",
        tool_name,
        endpoint,
        server_id or "-",
        resolved_tool_name,
    )

    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True) as client:
            response = await client.post(endpoint, headers=headers, json=request_body)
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
        logger.exception("Dynamic MCP tool execution failed: tool=%s", tool_name)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"动态 MCP 工具执行失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )
