"""10 P0-2 真实 PG 冒烟：WorkspaceSkillRunService 起始→终态→查询 roundtrip。

用法（须显式提供 DATABASE_URL，密码不落库）：
    DATABASE_URL='postgresql+asyncpg://postgres:<密码>@localhost:15432/qianzhi' \
        python scripts/diag/p02_pg_smoke_20261125.py

对本地栈 qianzhi-db（alembic 已到 0071，含 0070 workspace_skill_runs）：
1. record_started → DB 出现 running 行；
2. record_succeeded / record_failed → 终态唯一 + error_code 落库；
3. list_runs 查询端点同源服务返回正确排序；
4. expire_stale 把陈旧 running 行收口。
冒烟数据用专用 workspace/skill 前缀，结束后清理。
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / ".venv" / "Lib" / "site-packages"))

if not os.environ.get("DATABASE_URL"):
    print("请先设置 DATABASE_URL（含本地栈口令）；不在脚本内硬编码密码。")
    sys.exit(2)

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.models.workspace_skill_run import WorkspaceSkillRun  # noqa: E402
from app.services.skill_run_errors import SkillRunError  # noqa: E402
from app.services.workspace_skill_run_service import (  # noqa: E402
    WorkspaceSkillRunService,
    serialize_skill_run,
)

MARK = f"acc-{uuid4().hex[:8]}"
WS = f"ws-acc-{MARK}"
SKILL_ID = f"skill-acc-{MARK}"


class _FakeSkill:
    id = SKILL_ID
    workspace_id = WS
    name = "acceptance-smoke-skill"
    version = "v1"


async def main() -> int:
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    checks: list[tuple[str, bool]] = []
    async with session_factory() as session:
        service = WorkspaceSkillRunService(session)

        run_ok = uuid4().hex
        await service.record_started(skill=_FakeSkill(), runner_run_id=run_ok, package_sha256="a" * 64)
        await session.commit()
        row = await session.get(WorkspaceSkillRun, run_ok)
        checks.append(("started 行存在且 running", row is not None and row.status == "running"))

        await service.record_succeeded(run_ok, duration_ms=123, artifact_count=2, stdout_chars=10, stderr_chars=0)
        await session.commit()
        row = await session.get(WorkspaceSkillRun, run_ok)
        checks.append(
            ("succeeded 终态唯一+计数落库", row.status == "succeeded" and row.artifact_count == 2 and row.duration_ms == 123)
        )

        run_bad = uuid4().hex
        await service.record_started(skill=_FakeSkill(), runner_run_id=run_bad, package_sha256="b" * 64)
        await session.commit()
        error = SkillRunError("skill_runner_timeout")
        await service.record_failed(run_bad, error=error)
        await session.commit()
        row = await session.get(WorkspaceSkillRun, run_bad)
        checks.append(("failed(timed_out) 终态+error_code 落库", row.status == "timed_out" and row.error_code == "skill_runner_timeout"))

        runs = await service.list_runs(workspace_id=WS, skill_id=SKILL_ID, limit=10)
        checks.append(("list_runs 返回 2 行", len(runs) == 2))
        payload = serialize_skill_run(runs[0])
        checks.append(("serialize 形状齐", all(key in payload for key in ("runId", "status", "errorCode", "durationMs"))))

        # expire_stale：手工把 created_at 拨旧再收口
        run_stale = uuid4().hex
        await service.record_started(skill=_FakeSkill(), runner_run_id=run_stale, package_sha256="c" * 64)
        await session.commit()
        from sqlalchemy import update

        await session.execute(
            update(WorkspaceSkillRun)
            .where(WorkspaceSkillRun.id == run_stale)
            .values(created_at=datetime.now(timezone.utc) - timedelta(hours=2))
        )
        await session.commit()
        reaped = await service.expire_stale(older_than_seconds=900)
        await session.commit()
        row = await session.get(WorkspaceSkillRun, run_stale)
        checks.append(("expire_stale 收口陈旧行", reaped >= 1 and row.status == "failed" and row.error_code == "skill_run_unexpected_error"))

    async with session_factory() as session:
        await session.execute(delete(WorkspaceSkillRun).where(WorkspaceSkillRun.workspace_id == WS))
        await session.commit()
    await engine.dispose()

    print(f"冒烟标记 {MARK}")
    all_ok = True
    for name, ok in checks:
        print(("PASS" if ok else "FAIL"), name)
        all_ok = all_ok and ok
    print("P0-2 真实 PG 冒烟:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
