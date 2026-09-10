import pytest

from app.core.agent.postgres_persistence import (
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
