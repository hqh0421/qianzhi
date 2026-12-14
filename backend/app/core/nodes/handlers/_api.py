"""API / HTTP 请求节点处理器。"""

from __future__ import annotations

import json

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler, coerce_bool, default_headers, parse_json_or_dict
from app.core.nodes.utils import get_upstream_output, render_template


class ApiNodeHandler(BaseNodeHandler):
    """HTTP 请求节点，对齐 Sim api block + http_request tool。"""
    node_type = "api"
    MAX_RESPONSE_BODY_BYTES = 10 * 1024 * 1024

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import httpx

        config = self.config(context)
        method = str(config.get("method", "GET")).upper()
        url = render_template(config.get("url", ""), context.user_input, context.step_outputs, context.variables)
        if not url:
            return NodeExecutionResult(status="failed", output="未配置 URL", error="HTTP 请求节点必须配置 URL")

        # Path Params
        path_params = parse_json_or_dict(config.get("pathParams", ""))
        for key, value in path_params.items():
            url = url.replace(f":{key}", str(value))

        # Query Params
        query_params = parse_json_or_dict(config.get("params", ""))
        if query_params:
            separator = "&" if "?" in url else "?"
            parts = [f"{k}={v}" for k, v in query_params.items() if v is not None]
            if parts:
                url += separator + "&".join(parts)

        # Headers
        headers = default_headers()
        user_headers = parse_json_or_dict(config.get("headers", ""))
        headers.update({str(k): str(v) for k, v in user_headers.items()})

        # Body
        body = None
        raw_body = config.get("body", "")
        if raw_body:
            rendered = render_template(str(raw_body), context.user_input, context.step_outputs, context.variables)
            try:
                body = json.loads(rendered)
            except (json.JSONDecodeError, TypeError):
                body = rendered

        # useInput — 默认关闭，只在用户显式开启时才用上游输出覆盖 body
        if coerce_bool(config.get("useInput", False), False) and context.step_outputs:
            upstream = get_upstream_output(str(context.node.get("id") or ""), context.step_outputs, context.edges)
            if upstream:
                try:
                    body = json.loads(upstream)
                except (json.JSONDecodeError, TypeError):
                    body = upstream

        # FormData
        form_data = parse_json_or_dict(config.get("formData", ""))

        # Cookies
        cookies = parse_json_or_dict(config.get("cookies", ""))

        # Authentication
        auth_type = str(config.get("authentication", "none")).lower()
        auth_username = config.get("authUsername", "")
        auth_password = config.get("authPassword", "")
        auth = None
        if auth_type == "basic" and auth_username:
            auth = httpx.BasicAuth(str(auth_username), str(auth_password or ""))
        elif auth_type == "bearer":
            token = str(auth_password or auth_username or "")
            if token:
                headers["Authorization"] = f"Bearer {token}"
        elif auth_type == "api_key":
            key = str(auth_password or auth_username or "")
            if key:
                headers["x-api-key"] = key

        # Timeout
        timeout_raw = float(config.get("timeout", 30))
        timeout_seconds = timeout_raw / 1000.0 if timeout_raw > 600 else timeout_raw

        # Retry
        max_retries = 0 if context.disallow_http_replay else int(config.get("retries", 0))
        retry_delay_ms = float(config.get("retryDelayMs", 500))
        retry_max_delay_ms = float(config.get("retryMaxDelayMs", 30000))
        retry_non_idempotent = coerce_bool(config.get("retryNonIdempotent", False), False)
        is_idempotent = method in ("GET", "HEAD", "PUT", "DELETE")
        if not is_idempotent and not retry_non_idempotent:
            max_retries = 0

        # Execute with retry
        last_error = None
        attempt = 0
        while attempt <= max_retries:
            try:
                return await self._do_request(method, url, headers, body, form_data, cookies, auth, timeout_seconds, config, context)
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                last_error = exc
                is_retryable = isinstance(exc, httpx.TimeoutException) or (isinstance(exc, httpx.RequestError) and not exc.request)
                if attempt >= max_retries or not is_retryable:
                    break
                import asyncio
                delay = min(retry_delay_ms * (2 ** attempt), retry_max_delay_ms) / 1000.0
                await asyncio.sleep(delay)
                attempt += 1
            except Exception as exc:
                last_error = exc
                break

        if isinstance(last_error, httpx.TimeoutException):
            error = f"HTTP 请求超时（{timeout_seconds}s）：{method} {url}"
        elif isinstance(last_error, httpx.RequestError):
            error = f"HTTP 请求失败：{str(last_error)[:300]}"
        else:
            error = f"HTTP 请求异常：{str(last_error or '未知错误')[:300]}"
        return NodeExecutionResult(status="failed", output=error, error=error)

    async def _do_request(self, method, url, headers, body, form_data, cookies, auth, timeout_seconds, config, context):
        import httpx

        async with httpx.AsyncClient(
            timeout=timeout_seconds, follow_redirects=not context.disallow_http_replay, auth=auth
        ) as client:
            request_kwargs = {"method": method, "url": url, "headers": headers}
            if cookies:
                request_kwargs["cookies"] = cookies

            if form_data:
                request_kwargs["data"] = form_data
                headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
            elif method not in ("GET", "HEAD") and body is not None:
                ct_lower = headers.get("Content-Type", "").lower()
                if "x-www-form-urlencoded" in ct_lower and isinstance(body, (dict, list)):
                    from urllib.parse import urlencode
                    request_kwargs["content"] = urlencode(body).encode("utf-8")
                    headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
                elif isinstance(body, (dict, list)):
                    request_kwargs["json"] = body
                    headers.setdefault("Content-Type", "application/json")
                else:
                    body_str = str(body)
                    if "xml" in ct_lower:
                        request_kwargs["content"] = body_str.encode("utf-8")
                        headers.setdefault("Content-Type", "application/xml")
                    else:
                        try:
                            request_kwargs["json"] = json.loads(body_str)
                            headers.setdefault("Content-Type", "application/json")
                        except (json.JSONDecodeError, TypeError):
                            request_kwargs["content"] = body_str.encode("utf-8")
                            headers.setdefault("Content-Type", "text/plain; charset=utf-8")

            response = await client.request(**request_kwargs)
            if context.disallow_http_replay and not response.is_success:
                return NodeExecutionResult(status="failed", error="外部写请求未收到成功响应。")

            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > self.MAX_RESPONSE_BODY_BYTES:
                error = f"响应体过大（{int(content_length)} bytes），超过 {self.MAX_RESPONSE_BODY_BYTES} bytes 限制"
                return NodeExecutionResult(status="failed", output=error, error=error)

            response_text = response.text[:self.MAX_RESPONSE_BODY_BYTES]
            try:
                response_data = response.json()
            except (json.JSONDecodeError, ValueError):
                response_data = None

            output_mode = str(config.get("output", "fullResponse")).lower()
            if output_mode == "none":
                output_value = None
            elif output_mode == "selectedData" and isinstance(response_data, dict):
                output_value = response_data
            else:
                output_value = response_data if response_data is not None else response_text[:5000]

            save_to = config.get("saveTo", "")
            if save_to:
                context.variables[str(save_to)] = output_value if output_value is not None else response_text[:5000]
            context.variables[f"{context.node['id']}_status"] = response.status_code
            context.variables[f"{context.node['id']}_response"] = output_value if output_value is not None else response_text[:5000]

            output_data = {"status": response.status_code, "headers": dict(response.headers), "output": output_value}
            display = f"## {context.node['title']}\n**{method}** `{url}`\n\n**状态码**: {response.status_code}\n\n"
            if output_value is not None:
                body_str = json.dumps(output_value, ensure_ascii=False, indent=2) if isinstance(output_value, (dict, list)) else str(output_value)
                display += f"**响应**:\n```\n{body_str[:2000]}\n```"
            else:
                display += "**响应**: 已忽略"

            return NodeExecutionResult(output=display, outputs=output_data)
