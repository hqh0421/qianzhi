"""Child process used by the real PostgreSQL Agent event gate."""

import asyncio
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.core.agent.framework import AgentExecutionContext, NativeAgentEvent
from app.services.agent_event_store import PostgresAgentEventStore


async def main() -> None:
    workspace_id, conversation_id, actor_id, run_id = sys.argv[1:5]
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    create_session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        await PostgresAgentEventStore(create_session).append(
            NativeAgentEvent(
                type="run",
                phase="started",
                status="running",
                run_id=run_id,
                sequence=1,
                detail={
                    "prompt": {"content_hash": "hash", "chars": 10, "content": "private"},
                    "secret": "never-store",
                },
            ),
            context=AgentExecutionContext(
                workspace_id=workspace_id,
                conversation_id=conversation_id,
                actor_user_id=actor_id,
            ),
            thread_id="event-gate-thread",
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
