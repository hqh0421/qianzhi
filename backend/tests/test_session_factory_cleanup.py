from __future__ import annotations

import anyio
import pytest

from app.db.session_factory import close_session_safely, rollback_session_safely


class _FakeSession:
    def __init__(self) -> None:
        self.rolled_back = False
        self.closed = False

    async def rollback(self) -> None:
        await anyio.sleep(0)
        self.rolled_back = True

    async def close(self) -> None:
        await anyio.sleep(0)
        self.closed = True


@pytest.mark.asyncio
async def test_cleanup_returns_session_while_parent_cancel_scope_is_cancelled() -> None:
    session = _FakeSession()

    with anyio.CancelScope() as scope:
        scope.cancel()
        await rollback_session_safely(session)
        await close_session_safely(session)

    assert session.rolled_back is True
    assert session.closed is True
