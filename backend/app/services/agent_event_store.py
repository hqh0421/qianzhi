"""PostgreSQL persistence and cursor replay for native Agent events."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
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

#: run 完成事件里允许落库的缓存指标字段。三件一起放行才有意义：光有命中率、
#: 没有「是否上报」，读的人还是分不清 0.0 是故障还是没数据。
_CACHE_DETAIL_KEYS = ("cache_read_tokens", "cache_hit_rate", "cache_usage_reported")


@dataclass(frozen=True)
class PinnedRunCorrelation:
    plan_id: str
    plan_revision: int
    pinned_run_id: str


class PostgresAgentEventStore:
    """Append each event in its own short transaction via an existing session factory."""

    def __init__(self, session_factory, *, pinned_run: PinnedRunCorrelation | None = None):
        self._session_factory = session_factory
        self._pinned_run = pinned_run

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
        if self._pinned_run is not None:
            detail["event_contract_version"] = 2
            detail.update(asdict(self._pinned_run))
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
        # 缓存指标是整数/浮点计数，与 environment 同属「只含消费量」的元数据。
        # 它们此前不在白名单里，被静默丢弃，落库 detail 恒为空——于是「供应商没上报
        # 缓存字段」和「白名单漏了字段」表现完全一样，灰度 2026-11-12 就误判成了前者。
        # 这里用 ``key in`` 而不是判空，是因为 cache_hit_rate=None 本身是有效信息
        # （表示未上报）；过滤掉它，落库又回到「不知道空的是哪一种」。
        for key in _CACHE_DETAIL_KEYS:
            if key in event.detail:
                detail[key] = event.detail[key]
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
    return await _read_event_page(
        session, workspace_id, after_id, limit, AgentRunEvent.conversation_id == conversation_id
    )


async def replay_pinned_plan_events(
    session: Any,
    *,
    workspace_id: str,
    plan_id: str,
    plan_revision: int,
    after_id: int,
    limit: int,
) -> tuple[list[AgentRunEvent], int | None, bool]:
    """Read events for an already authorized plan version across its pinned runs."""
    detail = AgentRunEvent.detail
    return await _read_event_page(
        session, workspace_id, after_id, limit,
        detail["plan_id"].astext == plan_id,
        detail["plan_revision"].astext == str(plan_revision),
        detail["pinned_run_id"].astext.is_not(None),
    )


async def _read_event_page(
    session: Any, workspace_id: str, after_id: int, limit: int, *scope,
) -> tuple[list[AgentRunEvent], int | None, bool]:
    safe_limit = max(1, min(limit, 500))
    rows = (
        (
            await session.execute(
                select(AgentRunEvent)
                .where(
                    AgentRunEvent.workspace_id == workspace_id,
                    AgentRunEvent.id > max(0, after_id),
                    *scope,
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
