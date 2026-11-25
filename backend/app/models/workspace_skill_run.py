"""Skill Run 持久化生命周期（模块 10 P0-2/S1）。

每次 run_user_skill 一行，可回答"这个 Skill 最近跑过吗、成败如何、为何失败"。
状态机：running → succeeded / failed / timed_out（终态唯一；reaper 兜底另行）。
error_code 是 skill_run_errors.STABLE 枚举，与工具结果 data.errorCode 同源。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

SKILL_RUN_STATUS_RUNNING = "running"
SKILL_RUN_STATUS_SUCCEEDED = "succeeded"
SKILL_RUN_STATUS_FAILED = "failed"
SKILL_RUN_STATUS_TIMED_OUT = "timed_out"

_SKILL_RUN_TERMINAL = frozenset(
    {SKILL_RUN_STATUS_SUCCEEDED, SKILL_RUN_STATUS_FAILED, SKILL_RUN_STATUS_TIMED_OUT}
)


def is_skill_run_terminal(status: str) -> bool:
    return str(status or "") in _SKILL_RUN_TERMINAL


class WorkspaceSkillRun(Base):
    __tablename__ = "workspace_skill_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    skill_id: Mapped[str] = mapped_column(String(64), index=True)
    skill_name: Mapped[str] = mapped_column(String(128), index=True)
    skill_version: Mapped[str] = mapped_column(String(64), default="")
    package_sha256: Mapped[str] = mapped_column(String(64), default="")
    runner_run_id: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), index=True, default=SKILL_RUN_STATUS_RUNNING)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    error_detail: Mapped[str] = mapped_column(Text, default="")
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    artifact_count: Mapped[int] = mapped_column(Integer, default=0)
    stdout_chars: Mapped[int] = mapped_column(Integer, default=0)
    stderr_chars: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
