import pytest

from app.core.agent.abort import AbortError, AbortSignal
from app.core.agent.postgres_persistence import (
    AgentCapacityExceededError,
    PostgresAgentPersistence,
    PostgresRunLease,
    RunLeaseLostError,
)


class Cursor:
    def __init__(self, row=None, *, rowcount=1):
        self._row = row
        self.rowcount = rowcount

    async def fetchone(self):
        return self._row


class OwnershipConnection:
    def __init__(self, row):
        self.row = row

    async def execute(self, query, params=None):
        return Cursor(self.row)


class FullCapacityConnection:
    async def execute(self, query, params=None):
        return Cursor({"owned": False})


def lease(connection):
    return PostgresRunLease(
        connection,
        "thread-1",
        owner_id="owner-1",
        fencing_token=7,
        capacity_slot=2,
    )


@pytest.mark.asyncio
async def test_run_lease_accepts_only_current_unreleased_fencing_owner():
    active = lease(OwnershipConnection({"owner_id": "owner-1", "fencing_token": 7, "released_at": None}))
    await active.check_owned()

    stale = lease(OwnershipConnection({"owner_id": "owner-2", "fencing_token": 8, "released_at": None}))
    with pytest.raises(RunLeaseLostError):
        await stale.check_owned()


@pytest.mark.parametrize("capacity", [0, 1025])
def test_persistence_rejects_invalid_cross_instance_capacity(capacity):
    with pytest.raises(ValueError, match="concurrency"):
        PostgresAgentPersistence("postgresql://unused", max_concurrent_runs=capacity)


@pytest.mark.asyncio
async def test_capacity_wait_is_bounded_and_reports_wait_time():
    persistence = PostgresAgentPersistence(
        "postgresql://unused",
        max_concurrent_runs=1,
        capacity_wait_seconds=0.01,
    )

    with pytest.raises(AgentCapacityExceededError) as raised:
        await persistence._acquire_capacity_slot(FullCapacityConnection(), "thread-1", None)

    assert raised.value.waited_seconds >= 0.01


@pytest.mark.asyncio
async def test_capacity_wait_obeys_request_deadline():
    persistence = PostgresAgentPersistence(
        "postgresql://unused",
        max_concurrent_runs=1,
        capacity_wait_seconds=1,
    )
    signal = AbortSignal()
    signal.set_deadline(0.01)

    with pytest.raises(AbortError, match="deadline_exceeded"):
        await persistence._acquire_capacity_slot(FullCapacityConnection(), "thread-1", signal)


@pytest.mark.parametrize("wait_seconds", [-0.1, 30.1])
def test_persistence_rejects_invalid_capacity_wait(wait_seconds):
    with pytest.raises(ValueError, match="capacity wait"):
        PostgresAgentPersistence("postgresql://unused", capacity_wait_seconds=wait_seconds)
