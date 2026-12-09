"""Application-owned resources for the production native agent runtime."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack

from sqlalchemy.engine import make_url

from app.config import settings
from app.core.agent.postgres_persistence import PostgresAgentPersistence
from app.libs.logging import get_logger

logger = get_logger("service.native_runtime_resources")


def build_runtime_conninfo(database_url: str) -> str:
    """Convert the SQLAlchemy async URL to a psycopg connection URI."""
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        raise ValueError("Agent runtime persistence requires PostgreSQL")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


class AgentNativeRuntimeResources:
    """Own one saver lifecycle for the API process; requests only borrow it."""

    #: v3.0.1 P5（B1）：open 的无界等待窗口——DB 隧道异常时 psycopg 连接
    # （connect_timeout 只管 TCP 建连，隧道半开/代理 accept 后黑洞不受管）
    # 曾实测挂 ~10 分钟且持有启动锁。整段 open 包有界超时 + 有限重试：
    # 「无限挂起」变「有界失败」，fail-closed 语义不变（启动失败即显式报错）。
    OPEN_TIMEOUT_SECONDS = 60
    OPEN_MAX_ATTEMPTS = 3
    OPEN_RETRY_DELAY_SECONDS = 2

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
            last_error: BaseException | None = None
            for attempt in range(1, self.OPEN_MAX_ATTEMPTS + 1):
                stack = AsyncExitStack()
                persistence = PostgresAgentPersistence(
                    build_runtime_conninfo(settings.database_url),
                    schema=settings.agent_runtime_schema,
                    max_concurrent_runs=settings.agent_native_max_concurrent_runs,
                    capacity_wait_seconds=settings.agent_native_capacity_wait_seconds,
                )
                try:
                    await asyncio.wait_for(
                        stack.enter_async_context(persistence.open(setup=False)),
                        timeout=self.OPEN_TIMEOUT_SECONDS,
                    )
                except BaseException as exc:
                    await stack.aclose()
                    last_error = exc
                    if attempt >= self.OPEN_MAX_ATTEMPTS:
                        break
                    logger.warning(
                        "Native runtime open attempt %d/%d failed (%s), retrying in %ss",
                        attempt,
                        self.OPEN_MAX_ATTEMPTS,
                        type(exc).__name__,
                        self.OPEN_RETRY_DELAY_SECONDS,
                    )
                    await asyncio.sleep(self.OPEN_RETRY_DELAY_SECONDS)
                    continue
                self._stack = stack
                self._persistence = persistence
                return
            raise RuntimeError(
                f"Native Agent runtime failed to open after {self.OPEN_MAX_ATTEMPTS} "
                f"bounded attempts: {last_error}"
            ) from last_error

    async def stop(self) -> None:
        async with self._lock:
            stack = self._stack
            self._stack = None
            self._persistence = None
            if stack is not None:
                await stack.aclose()


agent_native_runtime_resources = AgentNativeRuntimeResources()
