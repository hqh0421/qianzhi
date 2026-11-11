"""Application-owned resources for the production native agent runtime."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack

from sqlalchemy.engine import make_url

from app.config import settings
from app.core.agent.postgres_persistence import PostgresAgentPersistence


def build_runtime_conninfo(database_url: str) -> str:
    """Convert the SQLAlchemy async URL to a psycopg connection URI."""
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        raise ValueError("Agent runtime persistence requires PostgreSQL")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


class AgentNativeRuntimeResources:
    """Own one saver lifecycle for the API process; requests only borrow it."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._stack: AsyncExitStack | None = None
        self._persistence: PostgresAgentPersistence | None = None

    @property
    def persistence(self) -> PostgresAgentPersistence:
        if self._persistence is None:
            raise RuntimeError("Native Agent runtime resources are not started")
        return self._persistence

    async def start(self) -> None:
        async with self._lock:
            if self._stack is not None:
                return
            stack = AsyncExitStack()
            persistence = PostgresAgentPersistence(
                build_runtime_conninfo(settings.database_url),
                schema=settings.agent_runtime_schema,
                max_concurrent_runs=settings.agent_native_max_concurrent_runs,
                capacity_wait_seconds=settings.agent_native_capacity_wait_seconds,
            )
            try:
                await stack.enter_async_context(persistence.open(setup=False))
            except BaseException:
                await stack.aclose()
                raise
            self._stack = stack
            self._persistence = persistence

    async def stop(self) -> None:
        async with self._lock:
            stack = self._stack
            self._stack = None
            self._persistence = None
            if stack is not None:
                await stack.aclose()


agent_native_runtime_resources = AgentNativeRuntimeResources()
