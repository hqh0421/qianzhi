"""Opt-in pinned-plan delivery tests against an explicitly supplied disposable PostgreSQL database."""

import asyncio
import hashlib
import os
from datetime import UTC, datetime
from importlib import import_module
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.schema import CreateSchema, DropSchema

from app.api.v1 import agent_plans, identity
from app.core.agent.framework import AgentExecutionContext, NativeAgentEvent
from app.models.agent_plan import PLAN_STATUS_PINNED, AgentPlan
from app.models.agent_run_event import AgentRunEvent
from app.models.agent_trigger import AgentTrigger, AgentTriggerRun
from app.models.base import Base
from app.models.conversation import Conversation, ConversationMessage
from app.models.identity import User, Workspace
from app.services import agent_plan_service as plans
from app.services import agent_trigger_execution_service as triggers
from app.services.agent_event_store import PinnedRunCorrelation, PostgresAgentEventStore

DATABASE_ENV = "QIANZHI_PLAN_DELIVERY_TEST_DATABASE_URL"
WORKSPACE = "workspace-a"
OTHER_WORKSPACE = "workspace-b"
ACTOR = "plan-owner"
PLAN = "plan-1"
RUN = "run-1"
CONVERSATION = "conversation-1"
MESSAGE = "message-1"
CONTENT = "完整交付文本\n\n包含 Markdown 和中文。\n"
CONTENT_HASH = f"sha256:{hashlib.sha256(CONTENT.encode()).hexdigest()}"
RUNTIME_TABLES = [
    model.__table__
    for model in (
        User, Workspace, AgentTrigger, AgentTriggerRun, AgentPlan, Conversation,
        ConversationMessage, AgentRunEvent,
    )
]


@pytest.fixture
async def delivery_db(monkeypatch):
    dsn = os.getenv(DATABASE_ENV)
    if not dsn:
        pytest.skip(f"set {DATABASE_ENV} to a disposable PostgreSQL database URL")
    assert make_url(dsn).drivername == "postgresql+asyncpg", "an asyncpg PostgreSQL URL is required"

    schema = f"plan_delivery_test_{uuid4().hex}"
    engine = create_async_engine(
        dsn,
        poolclass=NullPool,
        connect_args={"server_settings": {"search_path": schema, "application_name": schema}},
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(plans, "session_factory", SimpleNamespace(create_session=sessions))
    monkeypatch.setattr(triggers, "session_factory", SimpleNamespace(create_session=sessions))

    def create_tables(connection):
        Base.metadata.create_all(connection, tables=RUNTIME_TABLES)
        migration = import_module("migrations.versions.20261213_0078_add_pinned_plan_deliveries")
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
            connection.execute(
                text(
                    "INSERT INTO agent_trigger_runs (id, trigger_id, workspace_id, trigger_type, status, "
                    "event_summary, input_snapshot, terminal_reason, cost) "
                    "VALUES ('legacy', 'plan:plan-1', 'workspace-a', 'pinned_plan', 'succeeded', '', '{}', '', '{}')"
                )
            )
            migration.upgrade()

    try:
        async with engine.begin() as connection:
            await connection.execute(CreateSchema(schema))
            await connection.run_sync(create_tables)

        async with sessions.begin() as session:
            session.add_all(
                [
                    Workspace(id=WORKSPACE, name="Workspace A", slug="workspace-a"),
                    Workspace(id=OTHER_WORKSPACE, name="Workspace B", slug="workspace-b"),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    AgentPlan(id=PLAN, workspace_id=WORKSPACE, plan_revision=1, status=PLAN_STATUS_PINNED),
                    Conversation(
                        id=CONVERSATION,
                        workspace_id=WORKSPACE,
                        surface="workspace_agent",
                        user_id=ACTOR,
                        messages=[ConversationMessage(id=MESSAGE, role="assistant", content=CONTENT)],
                    ),
                    AgentTriggerRun(
                        id=RUN,
                        workspace_id=WORKSPACE,
                        trigger_id=f"plan:{PLAN}",
                        trigger_type="pinned_plan",
                        status="running",
                        created_by=ACTOR,
                    ),
                ]
            )

        result = await triggers._finalize_run(
            f"plan:{PLAN}",
            run_id=RUN,
            workspace_id=WORKSPACE,
            execution={
                "status": "succeeded",
                "ref_type": "agent_session",
                "ref_id": CONVERSATION,
                "delivery_snapshot": {"content": CONTENT, "contentHash": CONTENT_HASH, "messageId": MESSAGE},
            },
            now=datetime.now(UTC),
        )
        assert result["status"] == "succeeded"
        yield sessions, schema
    finally:
        try:
            async with engine.begin() as connection:
                await connection.execute(DropSchema(schema, cascade=True, if_exists=True))
        finally:
            await engine.dispose()


async def _review(decision, *, workspace=WORKSPACE, run=RUN, actor=ACTOR, content_hash=CONTENT_HASH, reason=None):
    return await plans.review_plan_delivery(
        workspace,
        PLAN,
        run,
        actor_user_id=actor,
        decision=decision,
        content_hash=content_hash,
        reason=reason,
    )


async def _deliveries(workspace=WORKSPACE, *, actor=ACTOR, can_read=True):
    result = await plans.list_plan_runs(
        workspace,
        PLAN,
        actor_user_id=actor,
        can_read_delivery=can_read,
        can_review_delivery=True,
    )
    if result is None:
        return None
    rows, _ = result
    return {row["id"]: row["delivery"] for row in rows}


async def test_pinned_delivery_snapshot_and_review_persist(delivery_db):
    sessions, _ = delivery_db
    deliveries = await _deliveries()
    assert deliveries["legacy"] is None
    pending = deliveries[RUN]
    assert pending["state"] == "pending"
    assert pending["content"] == CONTENT
    assert pending["contentHash"] == CONTENT_HASH
    assert pending["canReview"] is True

    with pytest.raises(plans.DeliveryReviewConflictError):
        await _review("accepted", content_hash=f"sha256:{'0' * 64}")

    async with sessions.begin() as session:
        message = await session.get(ConversationMessage, MESSAGE)
        message.content = "消息内容在交付后编辑。"

    review = await _review("accepted")
    assert review["state"] == "accepted"
    assert review["canReview"] is False
    assert review["reviewedBy"] == ACTOR
    assert datetime.fromisoformat(review["reviewedAt"]).tzinfo is not None
    assert (await _deliveries())[RUN] == review
    assert review["content"] == CONTENT
    assert await _review("accepted") == review

    async with sessions() as session:
        legacy = await session.get(AgentTriggerRun, "legacy")
        assert legacy.delivery_snapshot is None
        assert legacy.delivery_review is None
        row = await session.get(AgentTriggerRun, RUN)
        assert row.delivery_snapshot == {"content": CONTENT, "contentHash": CONTENT_HASH, "messageId": MESSAGE}
        assert row.delivery_review["reviewedAt"] == review["reviewedAt"]


async def test_pinned_delivery_rejects_wrong_workspace_and_source(delivery_db):
    sessions, _ = delivery_db
    assert await _deliveries(OTHER_WORKSPACE) is None
    assert await _review("accepted", workspace=OTHER_WORKSPACE) is None
    assert (await _deliveries(actor="different-user"))[RUN] is None
    assert await _review("accepted", actor="different-user") is None
    assert (await _deliveries(can_read=False))[RUN] is None

    async with sessions.begin() as session:
        conversation = await session.get(Conversation, CONVERSATION)
        conversation.workspace_id = OTHER_WORKSPACE

    assert (await _deliveries())[RUN] is None
    assert await _review("accepted") is None


async def test_pinned_delivery_concurrent_decisions_commit_once(delivery_db):
    sessions, schema = delivery_db
    async with sessions() as blocker:
        async with blocker.begin():
            await blocker.scalar(select(AgentTriggerRun).where(AgentTriggerRun.id == RUN).with_for_update())
            accepted = asyncio.create_task(_review("accepted"))
            rejected = asyncio.create_task(_review("returned", reason="缺少结论"))
            try:
                # Both writers must arrive before release. Without SELECT FOR UPDATE they
                # can both read pending and then block on their unconditional updates.
                async with asyncio.timeout(10):
                    async with sessions() as monitor:
                        while True:
                            blocked = await monitor.scalar(
                                text(
                                    "SELECT count(*) FROM pg_stat_activity "
                                    "WHERE application_name = :app AND wait_event_type = 'Lock'"
                                ),
                                {"app": schema},
                            )
                            if blocked == 2:
                                break
                            await monitor.rollback()
                            await asyncio.sleep(0.025)
            except BaseException:
                accepted.cancel()
                rejected.cancel()
                await asyncio.gather(accepted, rejected, return_exceptions=True)
                raise

    results = await asyncio.wait_for(asyncio.gather(accepted, rejected, return_exceptions=True), timeout=10)
    decisions = [result for result in results if isinstance(result, dict)]
    conflicts = [result for result in results if isinstance(result, plans.DeliveryReviewConflictError)]
    assert len(decisions) == len(conflicts) == 1, results
    assert (await _deliveries())[RUN] == decisions[0]


async def test_pinned_delivery_review_http_round_trip(delivery_db, monkeypatch):
    app = FastAPI()
    app.include_router(agent_plans.router, prefix="/api/v1/agent-plans")
    context = identity.WorkspaceContext(WORKSPACE, User(id=ACTOR), role="owner")

    async def authenticated_context():
        return context

    app.dependency_overrides[identity.current_workspace_context] = authenticated_context
    monkeypatch.setattr(identity.settings, "auth_enabled", True)
    runs_url = f"/api/v1/agent-plans/{PLAN}/runs"
    review_url = f"{runs_url}/{RUN}/review"

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        cookies={identity.CSRF_COOKIE: "integration-csrf"},
    ) as client:
        response = await client.get(runs_url)
        assert response.status_code == 200
        pending = next(row["delivery"] for row in response.json()["runs"] if row["id"] == RUN)
        assert pending["state"] == "pending"
        assert pending["canReview"] is True
        assert pending["content"] == CONTENT
        assert pending["contentHash"] == CONTENT_HASH

        returned = {"decision": "returned", "contentHash": pending["contentHash"]}
        assert (await client.post(review_url, json=returned)).status_code == 403
        headers = {"X-CSRF-Token": "integration-csrf"}
        assert (await client.post(review_url, json=returned, headers=headers)).status_code == 422
        returned["reason"] = "  缺少结论  "
        response = await client.post(review_url, json=returned, headers=headers)
        assert response.status_code == 200
        reviewed = response.json()["delivery"]
        assert reviewed["state"] == "returned"
        assert reviewed["reason"] == "缺少结论"
        assert reviewed["canReview"] is False
        assert reviewed["reviewedBy"] == ACTOR

        response = await client.post(
            review_url,
            json={"decision": "accepted", "contentHash": CONTENT_HASH},
            headers=headers,
        )
        assert response.status_code == 409
        refreshed = await client.get(runs_url)
        assert refreshed.status_code == 200
        assert next(row["delivery"] for row in refreshed.json()["runs"] if row["id"] == RUN) == reviewed

        context.workspace_id = OTHER_WORKSPACE
        assert (await client.get(runs_url)).status_code == 404
        assert (await client.post(review_url, json=returned, headers=headers)).status_code == 404


async def test_plan_audit_paginates_only_events_linked_to_the_requested_plan_version(delivery_db):
    sessions, _ = delivery_db
    async with sessions.begin() as session:
        session.add(User(id=ACTOR, email="actor@example.test", name="Plan owner", password_hash="test"))
        session.add_all([
            Conversation(id="run-conversation-2", workspace_id=WORKSPACE, key="run-2"),
            Conversation(id="foreign-conversation", workspace_id=OTHER_WORKSPACE, key="foreign"),
        ])
        plan = await session.get(AgentPlan, PLAN)
        plan.conversation_id = CONVERSATION

    fixtures = [
        (WORKSPACE, CONVERSATION, "ordinary", None),
        (WORKSPACE, CONVERSATION, "native-1", PinnedRunCorrelation(PLAN, 1, RUN)),
        (WORKSPACE, CONVERSATION, "wrong-plan", PinnedRunCorrelation("another-plan", 1, "other")),
        (WORKSPACE, CONVERSATION, "wrong-version", PinnedRunCorrelation(PLAN, 2, "other-revision")),
        (OTHER_WORKSPACE, "foreign-conversation", "wrong-tenant", PinnedRunCorrelation(PLAN, 1, RUN)),
        (WORKSPACE, "run-conversation-2", "native-2", PinnedRunCorrelation(PLAN, 1, "run-2")),
    ]
    for workspace, conversation_id, run_id, pinned_run in fixtures:
        store = PostgresAgentEventStore(sessions, pinned_run=pinned_run)
        await store.append(
            NativeAgentEvent(
                type="tool",
                phase="completed",
                status="succeeded",
                run_id=run_id,
                sequence=1,
                detail={"call_id": "call", "plan_id": PLAN, "plan_revision": 1, "pinned_run_id": "forged"},
            ),
            context=AgentExecutionContext(
                workspace_id=workspace, conversation_id=conversation_id, actor_user_id=ACTOR,
            ),
            thread_id="thread",
        )

    async with sessions() as session:
        for run_id, expected in [
            ("ordinary", {"call_id": "call"}),
            ("native-1", {
                "call_id": "call", "plan_id": PLAN, "plan_revision": 1, "pinned_run_id": RUN,
                "event_contract_version": 2,
            }),
        ]:
            actual = await session.scalar(select(AgentRunEvent.detail).where(AgentRunEvent.run_id == run_id))
            assert actual == expected

    app = FastAPI()
    app.include_router(agent_plans.router, prefix="/api/v1/agent-plans")
    context = identity.WorkspaceContext(WORKSPACE, User(id=ACTOR), role="owner")

    async def authenticated_context():
        return context

    app.dependency_overrides[identity.current_workspace_context] = authenticated_context
    path = f"/api/v1/agent-plans/{PLAN}/audit"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver",
    ) as client:
        response = await client.get(path, params={"limit": 1})
        assert response.status_code == 200
        first = response.json()
        assert first["hasMore"] is True
        assert first["planRevision"] == 1
        assert [(event["runId"], event["pinnedRunId"]) for event in first["events"]] == [("native-1", RUN)]

        response = await client.get(path, params={"after": first["nextCursor"]})
        assert response.status_code == 200
        second = response.json()
        assert second["hasMore"] is False
        assert [(event["runId"], event["pinnedRunId"]) for event in second["events"]] == [("native-2", "run-2")]

        context.workspace_id = OTHER_WORKSPACE
        cross_workspace = await client.get(path)
        missing = await client.get("/api/v1/agent-plans/missing/audit")
        assert cross_workspace.status_code == missing.status_code == 404
        assert cross_workspace.json() == missing.json()
        context.workspace_id = WORKSPACE
        context.role = "unauthorized"
        assert (await client.get(path)).status_code == 403


async def test_pinned_delivery_preserves_independent_decisions(delivery_db):
    sessions, _ = delivery_db
    second = "run-2"
    async with sessions.begin() as session:
        session.add(
            Conversation(
                id="conversation-2",
                key="second",
                workspace_id=WORKSPACE,
                surface="workspace_agent",
                user_id=ACTOR,
                messages=[ConversationMessage(id="message-2", role="assistant", content=CONTENT)],
            )
        )
        session.add(
            AgentTriggerRun(
                id=second,
                workspace_id=WORKSPACE,
                trigger_id=f"plan:{PLAN}",
                trigger_type="pinned_plan",
                status="succeeded",
                created_by=ACTOR,
                run_ref_type="agent_session",
                run_ref_id="conversation-2",
                delivery_snapshot={"content": CONTENT, "contentHash": CONTENT_HASH, "messageId": "message-2"},
            )
        )

    accepted = await _review("accepted")
    assert (await _deliveries())[second]["state"] == "pending"
    returned = await _review("returned", run=second, reason="Need evidence")
    assert await _review("returned", run=second, reason="Need evidence") == returned
    with pytest.raises(plans.DeliveryReviewConflictError):
        await _review("returned", run=second, reason="Replacement reason")
    assert await _deliveries() == {RUN: accepted, second: returned, "legacy": None}


async def test_invalid_snapshots_do_not_break_other_runs_or_allow_review(delivery_db):
    sessions, _ = delivery_db
    bad = {
        "missing-source": {"content": CONTENT, "contentHash": CONTENT_HASH},
        "mismatch": {"messageId": MESSAGE, "content": "changed", "contentHash": CONTENT_HASH},
        "empty": {"messageId": MESSAGE, "content": " ", "contentHash": f"sha256:{hashlib.sha256(b' ').hexdigest()}"},
        "invalid-json-shape": ["unexpected"],
    }
    async with sessions.begin() as session:
        session.add_all(
            AgentTriggerRun(
                id=run_id,
                workspace_id=WORKSPACE,
                trigger_id=f"plan:{PLAN}",
                trigger_type="pinned_plan",
                status="succeeded",
                created_by=ACTOR,
                run_ref_type="agent_session",
                run_ref_id=CONVERSATION,
                delivery_snapshot=snapshot,
            )
            for run_id, snapshot in bad.items()
        )

    deliveries = await _deliveries()
    assert deliveries[RUN]["state"] == "pending"
    for run_id in bad:
        assert deliveries[run_id] is None
        with pytest.raises(plans.DeliveryReviewConflictError):
            await _review("accepted", run=run_id)


async def test_review_waits_for_concurrent_source_removal(delivery_db):
    sessions, schema = delivery_db
    # The deleting transaction wins the race. A plain SELECT could still see
    # the previous row and incorrectly sign a result about to lose its source.
    async with sessions.begin() as deleting:
        await deleting.delete(await deleting.get(ConversationMessage, MESSAGE))
        await deleting.flush()
        review = asyncio.create_task(_review("accepted"))
        try:
            async with asyncio.timeout(10):
                async with sessions() as monitor:
                    while not review.done():
                        blocked = await monitor.scalar(
                            text(
                                "SELECT count(*) FROM pg_stat_activity "
                                "WHERE application_name = :app AND wait_event_type = 'Lock'"
                            ),
                            {"app": schema},
                        )
                        if blocked:
                            break
                        await monitor.rollback()
                        await asyncio.sleep(0.025)
        except BaseException:
            review.cancel()
            await asyncio.gather(review, return_exceptions=True)
            raise

    assert await asyncio.wait_for(review, timeout=10) is None
    assert (await _deliveries())[RUN] is None
    async with sessions() as session:
        assert (await session.get(AgentTriggerRun, RUN)).delivery_review is None
