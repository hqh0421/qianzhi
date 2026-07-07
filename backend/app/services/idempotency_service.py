"""Idempotency service for preventing duplicate request execution.

This service tracks request keys and caches responses to ensure that
repeated requests with the same idempotency key return the cached result
instead of being executed multiple times.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("service.idempotency")


class IdempotencyCache:
    """In-memory cache for idempotency responses."""

    def __init__(self, max_age_minutes: int = 5):
        self._cache: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._max_age = timedelta(minutes=max_age_minutes)

    async def get(self, key: str) -> dict[str, Any] | None:
        """Get cached response if it exists and is not expired."""
        async with self._lock:
            entry = self._cache.get(key)
            if not entry:
                return None

            # Check expiration
            created_at = entry.get("created_at")
            if created_at and datetime.now() - created_at > self._max_age:
                logger.debug("Idempotency key expired: key=%s", key)
                del self._cache[key]
                return None

            logger.debug("Idempotency cache hit: key=%s", key)
            return entry.get("response")

    async def set(self, key: str, response: dict[str, Any]) -> None:
        """Cache a response for the given key."""
        async with self._lock:
            self._cache[key] = {
                "response": response,
                "created_at": datetime.now(),
            }
            logger.debug("Idempotency cache set: key=%s", key)

            # Cleanup old entries periodically
            if len(self._cache) > 100:
                self._cleanup_expired()

    def _cleanup_expired(self) -> None:
        """Remove expired entries from cache."""
        now = datetime.now()
        expired_keys = [
            key
            for key, entry in self._cache.items()
            if now - entry.get("created_at", now) > self._max_age
        ]
        for key in expired_keys:
            del self._cache[key]
        if expired_keys:
            logger.debug("Cleaned up %d expired idempotency entries", len(expired_keys))


# Global cache instance
_cache = IdempotencyCache(max_age_minutes=5)


async def get_cached_response(idempotency_key: str) -> dict[str, Any] | None:
    """Get cached response for an idempotency key.

    Args:
        idempotency_key: The idempotency key to check

    Returns:
        Cached response dict if found and not expired, None otherwise
    """
    if not idempotency_key:
        return None

    return await _cache.get(idempotency_key)


async def cache_response(idempotency_key: str, response: dict[str, Any]) -> None:
    """Cache a response for an idempotency key.

    Args:
        idempotency_key: The idempotency key
        response: The response to cache
    """
    if not idempotency_key:
        return

    await _cache.set(idempotency_key, response)
