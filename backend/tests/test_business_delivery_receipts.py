"""BP-04 protected adapter/migration proof using the disposable plan DB fixture."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from importlib import import_module

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import func, select

from app.models.agent_plan import PLAN_STATUS_PINNED, PLAN_STATUS_RETIRED, AgentPlan
from app.models.agent_trigger import AgentTriggerRun
from app.models.business_delivery_receipt import BusinessDeliveryReceipt
from app.services.business_delivery_receipts import (
    AcceptedBusinessReceipt,
    BindingConflictError,
    BusinessReceiptStore,
    DeliveryBinding,
)
from tests.test_plan_delivery_postgres import (
    CONTENT_HASH,
    OTHER_WORKSPACE,
    PLAN,
    RUN,
    WORKSPACE,
)
from tests.test_plan_delivery_postgres import (
    delivery_db as delivery_db,
)

BINDING = DeliveryBinding(
    workspace_id=WORKSPACE,
    action_id="review-request-1",
    business_tenant_id="business-tenant-1",
    object_type="device",
    object_id="device-123",
    business_period="2026-12-15",
    plan_id=PLAN,
    plan_revision=1,
    run_id=RUN,
    content_hash=CONTENT_HASH,
)
WHEN = datetime(2026, 12, 15, 6, 0, tzinfo=UTC)


@pytest.fixture
async def receipt_db(delivery_db):
    sessions, _ = delivery_db
    migration = import_module("migrations.versions.20261215_0079_add_business_delivery_receipts")

    def upgrade(connection):
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

    async with sessions.begin() as session:
        conn = await session.connection()
        await conn.run_sync(upgrade)
        # The base fixture uses an older run with no recorded input revision.
        # A uniquely scoped binding requires the real pinned input snapshot.
        run = await session.get(AgentTriggerRun, RUN)
        run.input_snapshot = {"planId": PLAN, "planRevision": 1}

    return sessions


async def _lookup(store, binding=BINDING):
    return await store.lookup(
        binding.workspace_id, plan_id=binding.plan_id,
        plan_revision=binding.plan_revision, run_id=binding.run_id,
    )


async def _row_count(sessions):
    async with sessions() as session:
        return await session.scalar(select(func.count()).select_from(BusinessDeliveryReceipt))


async def test_exact_binding_and_concurrent_idempotent_confirmation(receipt_db):
    store = BusinessReceiptStore(receipt_db)
    assert await _lookup(store) is None
    reserves = await asyncio.gather(*(store.reserve(BINDING) for _ in range(4)))
    assert {r.state for r in reserves} == {"awaiting_authority"}
    assert await _row_count(receipt_db) == 1

    notice = AcceptedBusinessReceipt(BINDING, "authority-30", WHEN)
    arrived = asyncio.Barrier(4)

    async def read(expected):
        assert expected == BINDING
        await arrived.wait()
        return notice

    results = await asyncio.wait_for(
        asyncio.gather(*(store.reconcile(WORKSPACE, BINDING.action_id, read_authority=read) for _ in range(4))),
        timeout=12,
    )
    assert all(item.state == "confirmed" and item.receipt == notice for item in results)
    assert await _row_count(receipt_db) == 1
    restarted = BusinessReceiptStore(receipt_db)

    async def must_not_read(_):
        pytest.fail("confirmed retry must use the original stored receipt")

    assert (await restarted.reconcile(WORKSPACE, BINDING.action_id, read_authority=must_not_read)).receipt == notice
    assert (await _lookup(restarted)).receipt == notice
    assert await _lookup(restarted, replace(BINDING, plan_revision=2)) is None
    assert await _lookup(restarted, replace(BINDING, workspace_id=OTHER_WORKSPACE)) is None
    assert await restarted.reconcile(OTHER_WORKSPACE, BINDING.action_id, read_authority=must_not_read) is None


async def test_lookup_uncertainty_does_not_fabricate_acceptance_and_retry_uses_same_key(receipt_db):
    store = BusinessReceiptStore(receipt_db)
    await store.reserve(BINDING)
    calls = []

    async def lost(expected):
        calls.append(expected.action_id)
        raise TimeoutError

    async def mismatched(expected):
        return AcceptedBusinessReceipt(replace(expected, object_id="different-object"), "proof-other", WHEN)

    async def read(expected):
        calls.append(expected.action_id)
        return AcceptedBusinessReceipt(expected, "proof", WHEN)

    assert (await store.reconcile(WORKSPACE, BINDING.action_id, read_authority=lost)).state == "manual_review"
    assert (await store.reconcile(WORKSPACE, BINDING.action_id, read_authority=mismatched)).state == "manual_review"
    assert (await _lookup(BusinessReceiptStore(receipt_db))).state == "manual_review"
    assert (await store.reconcile(WORKSPACE, BINDING.action_id, read_authority=read)).state == "confirmed"
    assert calls == [BINDING.action_id, BINDING.action_id]


async def test_one_period_and_run_conflicts_never_replace_original(receipt_db):
    store = BusinessReceiptStore(receipt_db)
    async with receipt_db.begin() as session:
        first = await session.get(AgentTriggerRun, RUN)
        session.add(AgentTriggerRun(
            id="run-2", trigger_id=first.trigger_id, workspace_id=WORKSPACE, trigger_type="pinned_plan",
            status="succeeded", run_ref_type=first.run_ref_type, run_ref_id=first.run_ref_id,
            delivery_snapshot=first.delivery_snapshot, input_snapshot=first.input_snapshot,
        ))
    assert (await store.reserve(BINDING)).state == "awaiting_authority"
    with pytest.raises(BindingConflictError):
        await store.reserve(replace(BINDING, run_id="run-2", action_id="action-2"))
    with pytest.raises(BindingConflictError):
        await store.reserve(replace(BINDING, business_period="2026-12-16", action_id="action-2"))
    second = replace(BINDING, run_id="run-2", action_id="action-2", business_period="2026-12-16")
    assert (await store.reserve(second)).state == "awaiting_authority"

    async def duplicate_receipt(expected):
        return AcceptedBusinessReceipt(expected, "same-receipt", WHEN)

    results = await asyncio.gather(*(
        store.reconcile(WORKSPACE, action, read_authority=duplicate_receipt)
        for action in (BINDING.action_id, second.action_id)
    ))
    assert {result.state for result in results} == {"confirmed", "manual_review"}
    async with receipt_db() as session:
        assert await session.scalar(
            select(func.count()).select_from(BusinessDeliveryReceipt)
            .where(BusinessDeliveryReceipt.receipt_id.is_not(None))
        ) == 1


async def test_late_old_receipt_never_advances_successor_or_plan_review(receipt_db):
    store = BusinessReceiptStore(receipt_db)
    for invalid in (replace(BINDING, plan_revision=2), replace(BINDING, content_hash=f"sha256:{'0' * 64}")):
        with pytest.raises(BindingConflictError):
            await store.reserve(invalid)
    await store.reserve(BINDING)
    async with receipt_db.begin() as session:
        plan = await session.get(AgentPlan, PLAN)
        plan.status = PLAN_STATUS_RETIRED
        session.add(AgentPlan(id="new-plan", workspace_id=WORKSPACE, plan_revision=2, status=PLAN_STATUS_PINNED))

    async def authority(expected):
        return AcceptedBusinessReceipt(expected, "late-proof", WHEN)

    assert (await store.reconcile(WORKSPACE, BINDING.action_id, read_authority=authority)).state == "confirmed"
    assert await _lookup(store, replace(BINDING, plan_id="new-plan", plan_revision=2)) is None
    async with receipt_db() as session:
        assert (await session.get(AgentPlan, PLAN)).status == PLAN_STATUS_RETIRED
        assert (await session.get(AgentPlan, "new-plan")).status == PLAN_STATUS_PINNED
        assert (await session.get(AgentTriggerRun, RUN)).delivery_review is None
