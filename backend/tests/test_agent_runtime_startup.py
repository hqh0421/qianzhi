from unittest.mock import AsyncMock

import pytest

from app import main
from app.config import Settings


def test_native_is_the_v2_default(monkeypatch) -> None:
    monkeypatch.delenv("AGENT_RUNTIME_BACKEND", raising=False)

    assert Settings(_env_file=None).agent_runtime_backend == "native"


@pytest.mark.asyncio
async def test_native_startup_is_fail_closed(monkeypatch) -> None:
    start = AsyncMock(side_effect=RuntimeError("schema is stale"))
    monkeypatch.setattr(main.settings, "agent_runtime_backend", "native")
    monkeypatch.setattr(main.agent_native_runtime_resources, "start", start)

    with pytest.raises(RuntimeError, match="schema is stale"):
        await main.start_agent_runtime_resources()

    start.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_legacy_rollback_skips_native_storage(monkeypatch) -> None:
    start = AsyncMock()
    stop = AsyncMock()
    monkeypatch.setattr(main.settings, "agent_runtime_backend", "legacy")
    monkeypatch.setattr(main.agent_native_runtime_resources, "start", start)
    monkeypatch.setattr(main.agent_native_runtime_resources, "stop", stop)

    started = await main.start_agent_runtime_resources()
    await main.stop_agent_runtime_resources(started)

    assert started is False
    start.assert_not_awaited()
    stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_started_native_resources_are_released(monkeypatch) -> None:
    start = AsyncMock()
    stop = AsyncMock()
    monkeypatch.setattr(main.settings, "agent_runtime_backend", "native")
    monkeypatch.setattr(main.agent_native_runtime_resources, "start", start)
    monkeypatch.setattr(main.agent_native_runtime_resources, "stop", stop)

    started = await main.start_agent_runtime_resources()
    await main.stop_agent_runtime_resources(started)

    assert started is True
    start.assert_awaited_once_with()
    stop.assert_awaited_once_with()
