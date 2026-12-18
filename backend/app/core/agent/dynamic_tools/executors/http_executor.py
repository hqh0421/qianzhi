from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.config import settings
from app.core.agent.dynamic_tools.executors.mcp_executor import _render_headers_safely
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.libs.outbound_url import request_with_response_limit, validate_outbound_url

_MAX_REDIRECTS = 5


def _render_value(value: Any, payload: dict[str, Any]) -> Any:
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


async def execute_http_tool(tool_config: dict[str, Any], payload: dict[str, Any]) -> AgentToolExecutionResult:
    method = str(tool_config.get("method", "POST")).upper()
    url = _render_value(str(tool_config.get("url", "")), payload)
    if not url:
        return AgentToolExecutionResult(ok=False, summary="动态 HTTP 工具缺少 URL", errors=["config.url is required"])

    headers = _render_headers_safely(tool_config.get("headers") or {}, payload)
    query = _render_value(tool_config.get("query") or {}, payload)
    body_template = tool_config.get("body")
    body = _render_value(body_template, payload) if body_template not in (None, "") else payload
    timeout_seconds = float(tool_config.get("timeoutSeconds") or 30)

    try:
        current_url = await validate_outbound_url(
            url,
            allow_private_network=settings.integration_allow_private_network,
        )
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False, trust_env=False) as client:
            for redirect_count in range(_MAX_REDIRECTS + 1):
                response = await request_with_response_limit(
                    client,
                    method,
                    current_url,
                    max_bytes=settings.integration_max_response_bytes,
                    headers=headers,
                    params=query,
                    json=body,
                )
                if not response.is_redirect:
                    break
                location = response.headers.get("location", "")
                if not location or redirect_count >= _MAX_REDIRECTS:
                    raise ValueError("动态 HTTP 工具重定向次数超限或缺少目标地址")
                current_url = await validate_outbound_url(
                    urljoin(str(response.url), location),
                    allow_private_network=settings.integration_allow_private_network,
                )
        response_text = response.text
        try:
            response_data = response.json()
        except (json.JSONDecodeError, ValueError):
            response_data = response_text
        ok = response.status_code < 400
        split_url = urlsplit(current_url)
        safe_url = urlunsplit((split_url.scheme, split_url.netloc, split_url.path, "", ""))
        summary = f"{method} {safe_url} -> HTTP {response.status_code}"
        return AgentToolExecutionResult(
            ok=ok,
            summary=summary,
            data={
                "status": response.status_code,
                "headers": dict(response.headers),
                "output": response_data,
            },
            errors=[] if ok else [response_text[:500] or summary],
        )
    except Exception as exc:
        return AgentToolExecutionResult(
            ok=False, summary=f"动态 HTTP 工具执行失败: {str(exc)[:200]}", errors=[str(exc)]
        )
