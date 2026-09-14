"""PostgreSQL persistence and cursor replay for native Agent events."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.core.agent.framework.contracts import AgentExecutionContext, NativeAgentEvent
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.agent_run_event import AgentRunEvent
from app.models.conversation import Conversation

logger = get_logger("agent.event_store")


class PostgresAgentEventStore:
    """Append each event in its own short transaction via an existing session factory."""

    def __init__(self, session_factory):
        self._session_factory = session_factory

    async def append(
        self,
        event: NativeAgentEvent,
        *,
        context: AgentExecutionContext,
        thread_id: str,
    ) -> None:
        if not context.workspace_id or not context.conversation_id or not context.actor_user_id:
            raise PermissionError("Persisted Agent events require workspace, conversation and actor")
        detail = _safe_event_detail(event)
        async with self._session_factory() as session:
            statement = (
                insert(AgentRunEvent)
                .values(
                    workspace_id=context.workspace_id,
                    conversation_id=context.conversation_id,
                    actor_user_id=context.actor_user_id,
                    thread_id=thread_id,
                    run_id=event.run_id,
                    sequence=event.sequence,
                    event_type=event.type,
                    phase=event.phase,
                    status=event.status,
                    name=event.name,
                    detail=detail,
                )
                .on_conflict_do_nothing(index_elements=["run_id", "sequence"])
            )
            await session.execute(statement)
            await session.commit()


def _safe_event_detail(event: NativeAgentEvent) -> dict[str, Any]:
    """Persist only contract metadata; raw prompts, credentials and approval keys stay ephemeral."""
    if event.type == "run":
        prompt = event.detail.get("prompt")
        detail = {
            key: event.detail[key]
            for key in ("deadline_ms", "reason")
            if event.detail.get(key) is not None
        }
        if isinstance(prompt, dict):
            detail["prompt"] = {key: prompt[key] for key in ("content_hash", "chars") if key in prompt}
        environment = event.detail.get("environment")
        if isinstance(environment, dict):
            # Quota usage is consumption counts and integer limits only by construction.
            detail["environment"] = environment
        return detail
    allowed_keys = {
        "model": ("attempt",),
        "tool": ("call_id", "ok"),
        "approval": ("call_id",),
    }.get(event.type, ())
    return {key: event.detail[key] for key in allowed_keys if key in event.detail}


async def replay_agent_events(
    session: Any,
    *,
    workspace_id: str,
    conversation_id: str,
    after_id: int = 0,
    limit: int = 100,
) -> tuple[list[AgentRunEvent], int | None, bool] | None:
    """Replay one workspace conversation after an opaque monotonic cursor."""
    conversation_exists = await session.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if conversation_exists is None:
        return None
    safe_limit = max(1, min(limit, 500))
    rows = (
        (
            await session.execute(
                select(AgentRunEvent)
                .where(
                    AgentRunEvent.workspace_id == workspace_id,
                    AgentRunEvent.conversation_id == conversation_id,
                    AgentRunEvent.id > max(0, after_id),
                )
                .order_by(AgentRunEvent.id.asc())
                .limit(safe_limit + 1)
            )
        )
        .scalars()
        .all()
    )
    has_more = len(rows) > safe_limit
    page = list(rows[:safe_limit])
    next_cursor = page[-1].id if page else None
    return page, next_cursor, has_more


async def prune_expired_agent_events(
    create_session,
    *,
    retention_days: int,
    batch_size: int,
    now: datetime | None = None,
) -> int:
    """Delete one bounded batch; SKIP LOCKED lets multiple API instances cooperate safely."""
    safe_days = max(1, retention_days)
    safe_batch = max(1, min(batch_size, 50_000))
    cutoff = (now or datetime.now(UTC)) - timedelta(days=safe_days)
    candidate_ids = (
        select(AgentRunEvent.id)
        .where(AgentRunEvent.created_at < cutoff)
        .order_by(AgentRunEvent.id.asc())
        .limit(safe_batch)
        .with_for_update(skip_locked=True)
    )
    async with create_session() as session:
        result = await session.execute(delete(AgentRunEvent).where(AgentRunEvent.id.in_(candidate_ids)))
        await session.commit()
        return int(result.rowcount or 0)


async def agent_event_retention_loop() -> None:
    """Run bounded retention using the existing API-process lifecycle scheduler pattern."""
    interval = max(300, settings.agent_event_retention_interval_seconds)
    while True:
        try:
            deleted = await prune_expired_agent_events(
                session_factory.create_session,
                retention_days=settings.agent_event_retention_days,
                batch_size=settings.agent_event_retention_batch_size,
            )
            if deleted:
                logger.info("Expired Agent events pruned: count=%d", deleted)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Agent event retention tick failed")
        await asyncio.sleep(interval)
