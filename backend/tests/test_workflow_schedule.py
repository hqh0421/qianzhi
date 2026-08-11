from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from app.services.workflow_schedule_service import WorkflowScheduleService, calculate_next_run


def test_interval_schedule_calculates_next_run() -> None:
    now = datetime(2026, 8, 10, 1, 0, tzinfo=UTC)
    assert calculate_next_run(
        schedule_type="interval", now=now, timezone="Asia/Shanghai", interval_minutes=30
    ) == datetime(2026, 8, 10, 1, 30, tzinfo=UTC)


def test_daily_schedule_respects_timezone() -> None:
    now = datetime(2026, 8, 10, 1, 0, tzinfo=UTC)  # Shanghai 09:00
    assert calculate_next_run(
        schedule_type="daily", now=now, timezone="Asia/Shanghai", time_of_day="08:30"
    ) == datetime(2026, 8, 11, 0, 30, tzinfo=UTC)


def test_weekly_schedule_uses_python_weekdays() -> None:
    now = datetime(2026, 8, 10, 1, 0, tzinfo=UTC)  # Monday
    assert calculate_next_run(
        schedule_type="weekly", now=now, timezone="Asia/Shanghai", time_of_day="10:00", weekdays=[2]
    ) == datetime(2026, 8, 12, 2, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"schedule_type": "interval", "interval_minutes": 0},
        {"schedule_type": "daily", "time_of_day": "25:00"},
        {"schedule_type": "weekly", "time_of_day": "10:00", "weekdays": []},
        {"schedule_type": "daily", "time_of_day": "10:00", "timezone": "Invalid/Zone"},
    ],
)
def test_invalid_schedule_is_rejected(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        calculate_next_run(now=datetime.now(UTC), timezone=kwargs.pop("timezone", "Asia/Shanghai"), **kwargs)


def test_schedule_routes_are_mounted() -> None:
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'app.include_router(workflow_schedule.router, prefix="/api/v1/workflows"' in source


def test_lifespan_does_not_shadow_asyncio_module() -> None:
    from app.main import lifespan

    assert "asyncio" not in lifespan.__wrapped__.__code__.co_varnames


@pytest.mark.asyncio
async def test_canvas_schedule_node_creates_a_managed_schedule() -> None:
    session = Mock()
    result = Mock()
    result.scalars.return_value = []
    session.execute = AsyncMock(return_value=result)
    session.flush = AsyncMock()

    rows = await WorkflowScheduleService(session).sync_declarative_nodes(
        workspace_id="workspace",
        workflow={
            "id": "workflow",
            "nodes": [
                {
                    "id": "daily",
                    "type": "schedule_trigger",
                    "title": "Daily report",
                    "config": {
                        "scheduleType": "daily",
                        "timeOfDay": "09:00",
                        "timezone": "Asia/Shanghai",
                        "inputs": {"region": "east"},
                    },
                }
            ],
        },
    )

    assert len(rows) == 1
    assert rows[0].source_node_id == "daily"
    assert rows[0].schedule_type == "daily"
    assert rows[0].inputs == {"region": "east"}
    session.add.assert_called_once_with(rows[0])


@pytest.mark.asyncio
async def test_canvas_schedule_node_removal_deletes_only_managed_schedule() -> None:
    managed = Mock(source_node_id="removed")
    result = Mock()
    result.scalars.return_value = [managed]
    session = Mock()
    session.execute = AsyncMock(return_value=result)
    session.delete = AsyncMock()
    session.flush = AsyncMock()

    await WorkflowScheduleService(session).sync_declarative_nodes(
        workspace_id="workspace",
        workflow={"id": "workflow", "nodes": []},
    )

    session.delete.assert_awaited_once_with(managed)
