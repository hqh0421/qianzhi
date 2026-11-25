"""Skill Run 生命周期持久化服务（模块 10 P0-2/S1）。

每次 run_user_skill 一行：起始记 running，终态唯一回填（succeeded/failed/timed_out）。
行 id 直接复用 runner runId，工具结果、审计与该表可三方对账。
``error_code`` 取自 skill_run_errors 稳定枚举；陈旧 running 行由
``expire_stale`` 兜底收口（进程中断不留悬挂态）。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_skill_run import (
    SKILL_RUN_STATUS_FAILED,
    SKILL_RUN_STATUS_RUNNING,
    SKILL_RUN_STATUS_SUCCEEDED,
    SKILL_RUN_STATUS_TIMED_OUT,
    WorkspaceSkillRun,
)
from app.services.skill_run_errors import SkillRunError

_RUN_ID_PATTERN = re.compile(r"[^A-Za-z0-9_-]")


class WorkspaceSkillRunService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record_started(
        self,
        *,
        skill: Any,
        runner_run_id: str,
        package_sha256: str,
    ) -> str:
        run_id = _RUN_ID_PATTERN.sub("-", str(runner_run_id))[:64] or runner_run_id[:64]
        async with self._session.begin_nested():
            self._session.add(
                WorkspaceSkillRun(
                    id=run_id,
                    workspace_id=str(skill.workspace_id),
                    skill_id=str(skill.id),
                    skill_name=str(skill.name),
                    skill_version=str(getattr(skill, "version", "") or ""),
                    package_sha256=package_sha256,
                    runner_run_id=run_id,
                    status=SKILL_RUN_STATUS_RUNNING,
                )
            )
        return run_id

    async def record_succeeded(
        self,
        run_id: str,
        *,
        duration_ms: int | None,
        artifact_count: int,
        stdout_chars: int,
        stderr_chars: int,
    ) -> None:
        async with self._session.begin_nested():
            row = await self._session.get(WorkspaceSkillRun, run_id)
            if row is None or row.status != SKILL_RUN_STATUS_RUNNING:
                return
            row.status = SKILL_RUN_STATUS_SUCCEEDED
            row.duration_ms = duration_ms
            row.artifact_count = artifact_count
            row.stdout_chars = stdout_chars
            row.stderr_chars = stderr_chars
            row.finished_at = datetime.now(timezone.utc)

    async def record_failed(self, run_id: str, *, error: SkillRunError) -> None:
        status = SKILL_RUN_STATUS_TIMED_OUT if error.code == "skill_runner_timeout" else SKILL_RUN_STATUS_FAILED
        async with self._session.begin_nested():
            row = await self._session.get(WorkspaceSkillRun, run_id)
            if row is None or row.status != SKILL_RUN_STATUS_RUNNING:
                return
            row.status = status
            row.error_code = error.code
            row.error_detail = error.summary[:2000]
            row.exit_code = error.exit_code
            row.finished_at = datetime.now(timezone.utc)

    async def expire_stale(self, *, older_than_seconds: int = 900) -> int:
        """把超过时限仍 running 的行收口为 failed（进程中断兜底），返回收口数量。"""
        threshold = datetime.now(timezone.utc) - timedelta(seconds=max(60, older_than_seconds))
        async with self._session.begin_nested():
            result = await self._session.execute(
                select(WorkspaceSkillRun).where(
                    WorkspaceSkillRun.status == SKILL_RUN_STATUS_RUNNING,
                    WorkspaceSkillRun.created_at < threshold,
                )
            )
            rows = list(result.scalars())
            for row in rows:
                row.status = SKILL_RUN_STATUS_FAILED
                row.error_code = "skill_run_unexpected_error"
                row.error_detail = "运行进程中断，超过陈旧时限后由平台收口"
                row.finished_at = datetime.now(timezone.utc)
            return len(rows)

    async def list_runs(self, *, workspace_id: str, skill_id: str, limit: int = 20) -> list[WorkspaceSkillRun]:
        result = await self._session.execute(
            select(WorkspaceSkillRun)
            .where(
                WorkspaceSkillRun.workspace_id == workspace_id,
                WorkspaceSkillRun.skill_id == skill_id,
            )
            .order_by(WorkspaceSkillRun.created_at.desc())
            .limit(max(1, min(int(limit), 100)))
        )
        return list(result.scalars())


def serialize_skill_run(row: WorkspaceSkillRun) -> dict[str, Any]:
    return {
        "runId": row.id,
        "skillId": row.skill_id,
        "skillName": row.skill_name,
        "skillVersion": row.skill_version,
        "packageSha256": row.package_sha256,
        "status": row.status,
        "errorCode": row.error_code,
        "errorDetail": row.error_detail,
        "exitCode": row.exit_code,
        "durationMs": row.duration_ms,
        "artifactCount": row.artifact_count,
        "stdoutChars": row.stdout_chars,
        "stderrChars": row.stderr_chars,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "finishedAt": row.finished_at.isoformat() if row.finished_at else None,
    }
