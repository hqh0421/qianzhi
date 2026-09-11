from pathlib import Path

import pytest

from app.core.agent.postgres_admission_queue import PostgresAdmissionQueue


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"tenant_id": "", "thread_id": "thread"}, "tenant_id"),
        ({"tenant_id": "tenant", "thread_id": ""}, "thread_id"),
        ({"tenant_id": "tenant", "thread_id": "thread", "ttl_seconds": 0}, "ttl_seconds"),
        ({"tenant_id": "tenant", "thread_id": "thread", "ttl_seconds": 3601}, "ttl_seconds"),
    ],
)
async def test_admission_ticket_enqueue_rejects_invalid_contract_before_connect(kwargs, message):
    queue = PostgresAdmissionQueue("postgresql://unused")

    with pytest.raises(ValueError, match=message):
        await queue.enqueue(**kwargs)


@pytest.mark.asyncio
async def test_admission_claim_rejects_invalid_worker_contract_before_connect():
    queue = PostgresAdmissionQueue("postgresql://unused")

    with pytest.raises(ValueError, match="worker_id"):
        await queue.claim_next(worker_id="")
    with pytest.raises(ValueError, match="claim_seconds"):
        await queue.claim_next(worker_id="worker", claim_seconds=301)
    with pytest.raises(ValueError, match="ticket_id must be a UUID"):
        await queue.claim_if_next(
            tenant_id="tenant",
            ticket_id="invalid",
            worker_id="worker",
        )
    with pytest.raises(ValueError, match="claim_token must be a UUID"):
        await queue.complete(ticket_id="00000000-0000-0000-0000-000000000000", claim_token="invalid")


def test_admission_ticket_migration_is_single_head_and_has_safety_constraints():
    migration = Path("migrations/versions/20260911_0062_add_agent_admission_tickets.py").read_text(encoding="utf-8")

    assert 'down_revision = "20260910_0061"' in migration
    assert "agent_admission_tickets" in migration
    assert "uq_agent_admission_active_thread" in migration
    assert "status = 'claimed'" in migration
    assert "claim_expires_at IS NOT NULL" in migration
