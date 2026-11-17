"""一次性运行时 schema provision（Phase 5 收口后的部署链必备步骤）。

Phase 5 起 ``PostgresAgentPersistence.open(setup=False)`` 在 API 启动时只**校验**
运行时 schema、不再自建（fail-closed：缺表直接拒绝启动）。Alembic 只管 public
schema，``agent_graph_snapshots`` / ``agent_pending_approvals`` 等运行时表归
``QianzhiAgentStore.setup()`` 幂等自建。两者由 compose 的一次性 ``migrations``
服务串起来：先 ``alembic upgrade head``，再跑本模块。

用法（容器内，DATABASE_URL 为 asyncpg 形态）：
    python -m app.core.agent.runtime_provision
"""

from __future__ import annotations

import asyncio
import os


def _psycopg_dsn() -> str:
    url = os.environ.get("DATABASE_URL") or ""
    if not url:
        raise SystemExit("DATABASE_URL is required for runtime schema provision")
    # migrations 服务的 DATABASE_URL 是 asyncpg 形态；psycopg 不认 +asyncpg 后缀。
    return url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgres+asyncpg://", "postgresql://"
    )


async def main() -> None:
    from app.core.agent.postgres_persistence import PostgresAgentPersistence

    dsn = _psycopg_dsn()
    async with PostgresAgentPersistence(dsn).open(setup=True):
        pass
    print("runtime schema provisioned", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
