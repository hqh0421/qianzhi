"""Database transaction boundaries for the legacy/default Agent runtime."""

from __future__ import annotations

from typing import Any


async def release_transaction_before_external_wait(session: Any | None) -> bool:
    """End an active transaction before an LLM or other unbounded network wait.

    Agent tool effects are step-scoped rather than turn-atomic. Committing them
    before the next model call prevents an idle transaction from pinning a pool
    connection or blocking concurrent DDL. A failed SQLAlchemy transaction is
    rolled back instead because it cannot be committed safely.
    """
    in_transaction = getattr(session, "in_transaction", None)
    if session is None or not callable(in_transaction) or not in_transaction():
        return False
    if not getattr(session, "is_active", True):
        await session.rollback()
    else:
        await session.commit()
    return True
