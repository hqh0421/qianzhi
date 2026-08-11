"""Cross-process lock for integration token refresh operations."""

from __future__ import annotations

import asyncio
import secrets
from contextlib import asynccontextmanager
from functools import wraps

from redis.asyncio import Redis

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("integration.refresh_lock")
_RELEASE_SCRIPT = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) end return 0"


class IntegrationRefreshLockTimeoutError(ValueError):
    pass


@asynccontextmanager
async def integration_refresh_lock(connection_id: str):
    normalized = str(connection_id or "").strip()
    if not normalized or not settings.integration_oauth_refresh_lock_enabled:
        yield
        return
    client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=settings.integration_oauth_refresh_lock_redis_timeout_seconds,
        socket_timeout=settings.integration_oauth_refresh_lock_redis_timeout_seconds,
    )
    key = f"qianzhi:integration:refresh:{normalized}"
    owner = secrets.token_urlsafe(24)
    acquired = False
    try:
        deadline = asyncio.get_running_loop().time() + settings.integration_oauth_refresh_lock_wait_seconds
        while True:
            try:
                acquired = bool(
                    await client.set(key, owner, nx=True, ex=settings.integration_oauth_refresh_lock_lease_seconds)
                )
            except Exception as exc:
                logger.warning("Redis refresh lock unavailable; using DB row lock: %s", str(exc)[:160])
                yield
                return
            if acquired:
                break
            if asyncio.get_running_loop().time() >= deadline:
                raise IntegrationRefreshLockTimeoutError("连接正在由其他实例刷新，请稍后重试")
            await asyncio.sleep(0.1)
        yield
    finally:
        if acquired:
            try:
                await client.eval(_RELEASE_SCRIPT, 1, key, owner)
            except Exception as exc:
                logger.warning("Failed to release refresh lock: %s", str(exc)[:160])
        await client.aclose()


def with_integration_refresh_lock(func):
    @wraps(func)
    async def wrapped(self, *args, **kwargs):
        connection_id = kwargs.get("connection_id")
        if not connection_id:
            connection_id = next((getattr(value, "id", "") for value in args if getattr(value, "id", "")), "")
        async with integration_refresh_lock(str(connection_id or "")):
            return await func(self, *args, **kwargs)

    return wrapped
