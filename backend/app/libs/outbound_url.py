from __future__ import annotations

import asyncio
import ipaddress
import socket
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
