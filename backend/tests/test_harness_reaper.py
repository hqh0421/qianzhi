"""Harness 编排行 reaper 单测：卡行落 failed、未执行 run 标 skipped（灰度 2026-11-12 缺口）。"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services import harness_reaper_service as reaper


def _scripted_session(results):
    """按 execute 调用顺序脚本化返回（优化行 → 实验行 → 每实验的未执行 run）。"""
    session = AsyncMock()
    scripted = []
    for rows in results:
        result = MagicMock()
        result.scalars.return_value.all.return_value = rows
        scripted.append(result)
    session.execute = AsyncMock(side_effect=scripted)
    return session


@pytest.mark.asyncio
async def test_reap_marks_stale_rows_failed_and_skips_runs():
    now = datetime.now(timezone.utc)
    optimization = SimpleNamespace(
        id="opt-1", status="running", updated_at=now - timedelta(hours=3), error_code="", error_message=""
    )
    experiment = SimpleNamespace(
        id="exp-1", status="running", updated_at=now - timedelta(hours=3), error_message="", finished_at=None
    )
    queued_run = SimpleNamespace(id="r1", status="queued", error_message="")
    running_run = SimpleNamespace(id="r2", status="running", error_message="")
    session = _scripted_session([[optimization], [experiment], [queued_run, running_run]])

    summary = await reaper.reap_stale_harness_rows(session, now=now, stale_after=timedelta(hours=2))

    assert summary == {"optimizations": 1, "experiments": 1, "runs": 2}
    assert optimization.status == "failed"
    assert optimization.error_code == "reaper_timeout"
    assert experiment.status == "failed"
    assert experiment.finished_at == now
    assert queued_run.status == "skipped"
    assert running_run.status == "skipped"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_reap_empty_results_commits_cleanly():
    """无卡行时零改动照常提交；新旧行过滤由 SQL 谓词承担，假 session 不评估 WHERE。"""
    session = _scripted_session([[], [], []])

    summary = await reaper.reap_stale_harness_rows(
        session, now=datetime.now(timezone.utc), stale_after=timedelta(hours=2)
    )

    assert summary == {"optimizations": 0, "experiments": 0, "runs": 0}
    session.commit.assert_awaited_once()
