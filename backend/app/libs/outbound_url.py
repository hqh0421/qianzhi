from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse


class OutboundUrlError(ValueError):
    """Raised when an outbound integration URL violates the egress policy."""


def _is_non_public_address(value: str) -> bool:
    address = ipaddress.ip_address(value)
    return not address.is_global


async def validate_outbound_url(url: str, *, allow_private_network: bool = False) -> str:
    """Validate an HTTP(S) URL before a server-side integration request.

    Production integrations default to public HTTPS destinations. Development
    and self-hosted private registries can be enabled explicitly through the
    deployment setting instead of accepting a per-request bypass.
    """
    normalized = str(url or "").strip()
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise OutboundUrlError("仅支持有效的 HTTP(S) URL")
    if parsed.username or parsed.password:
        raise OutboundUrlError("URL 不允许包含内联用户名或密码")
    if not allow_private_network and parsed.scheme != "https":
        raise OutboundUrlError("公网接入必须使用 HTTPS")

    hostname = parsed.hostname.rstrip(".").lower()
    if allow_private_network:
        return normalized
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise OutboundUrlError("默认禁止访问本机地址")

    try:
        literal_address = ipaddress.ip_address(hostname)
    except ValueError:
        literal_address = None
    if literal_address is not None:
        if not literal_address.is_global:
            raise OutboundUrlError("默认禁止访问私有、回环或保留地址")
        return normalized

    try:
        records = await asyncio.to_thread(
            socket.getaddrinfo,
            hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as exc:
        raise OutboundUrlError(f"无法解析远程主机: {hostname}") from exc

    addresses = {record[4][0] for record in records}
    if not addresses:
        raise OutboundUrlError(f"无法解析远程主机: {hostname}")
    if any(_is_non_public_address(address) for address in addresses):
        raise OutboundUrlError("域名解析到了私有、回环或保留地址")
    return normalized


def enforce_response_size_limit(response: Any, max_bytes: int) -> None:
    """Reject oversized external HTTP/MCP responses before parsing."""
    if max_bytes <= 0:
        return
    headers = getattr(response, "headers", None) or {}
    raw_len = None
    if hasattr(headers, "get"):
        raw_len = headers.get("content-length") or headers.get("Content-Length")
    if raw_len is not None:
        try:
            if int(str(raw_len).strip()) > max_bytes:
                raise OutboundUrlError(f"外部响应体积超过安全上限 ({max_bytes} bytes)")
        except ValueError:
            pass
    content = getattr(response, "content", None)
    if isinstance(content, (bytes, bytearray)):
        if len(content) > max_bytes:
            raise OutboundUrlError(f"外部响应体积超过安全上限 ({max_bytes} bytes)")
        return
    text = getattr(response, "text", None)
    if isinstance(text, str) and len(text.encode("utf-8")) > max_bytes:
        raise OutboundUrlError(f"外部响应体积超过安全上限 ({max_bytes} bytes)")


async def validate_templated_outbound_url(url: str, *, allow_private_network: bool = False) -> str:
    """Validate an HTTP(S) URL that may contain {{var}} placeholders outside scheme/host."""
    normalized = str(url or "").strip()
    if "{{" not in normalized:
        return await validate_outbound_url(normalized, allow_private_network=allow_private_network)
    parsed = urlparse(normalized)
    if "{{" in (parsed.scheme or "") or "{{" in (parsed.netloc or "") or not parsed.hostname:
        raise OutboundUrlError("URL 协议或主机名不允许使用模板变量")
    sanitized = re.sub(r"\{\{[^{}]*\}\}", "placeholder", normalized)
    await validate_outbound_url(sanitized, allow_private_network=allow_private_network)
    return normalized


@dataclass
class BufferedHttpResponse:
    status_code: int
    headers: Any
    content: bytes
    url: Any
    is_redirect: bool = False

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text)


async def request_with_response_limit(
    client: Any,
    method: str,
    url: str,
    *,
    max_bytes: int,
    **kwargs: Any,
) -> Any:
    """Send an HTTP request and abort streaming immediately if response exceeds max_bytes."""
    if not hasattr(client, "stream"):
        if method.upper() == "POST" and hasattr(client, "post"):
            response = await client.post(url, **kwargs)
        else:
            response = await client.request(method, url, **kwargs)
        if not getattr(response, "is_redirect", False):
            enforce_response_size_limit(response, max_bytes)
        return response

    async with client.stream(method, url, **kwargs) as response:
        if getattr(response, "is_redirect", False):
            return BufferedHttpResponse(
                status_code=response.status_code,
                headers=response.headers,
                content=b"",
                url=response.url,
                is_redirect=True,
            )
        if max_bytes > 0:
            raw_len = response.headers.get("content-length") or response.headers.get("Content-Length")
            if raw_len is not None:
                try:
                    if int(str(raw_len).strip()) > max_bytes:
                        raise OutboundUrlError(f"外部响应体积超过安全上限 ({max_bytes} bytes)")
                except ValueError:
                    pass
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if max_bytes > 0 and total > max_bytes:
                raise OutboundUrlError(f"外部响应体积超过安全上限 ({max_bytes} bytes)")
            chunks.append(chunk)
        return BufferedHttpResponse(
            status_code=response.status_code,
            headers=response.headers,
            content=b"".join(chunks),
            url=response.url,
            is_redirect=False,
        )
