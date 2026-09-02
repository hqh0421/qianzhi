"""Durable, redacted control-plane records for RPA browser runs."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.rpa_browser_task import RpaBrowserCheckpoint, RpaBrowserStep, RpaBrowserTask


def _digest(value: object) -> str:
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


class RpaBrowserTaskService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def start(
        self,
        *,
        task_id: str,
        workspace_id: str,
        actor_user_id: str,
        conversation_id: str | None,
        browser_session_id: str,
        origin: str,
        objective: str,
        execution_mode: str,
    ) -> RpaBrowserTask:
        row = RpaBrowserTask(
            id=task_id,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            conversation_id=conversation_id or None,
            browser_session_hash=_digest(browser_session_id),
            origin=origin,
            objective=objective,
            status="running",
            execution_mode=execution_mode,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def record_result(
        self,
        task: RpaBrowserTask,
        *,
        status: str,
        worker_steps: list[dict[str, Any]],
        failure_code: str | None = None,
        workflow_definition: dict[str, Any] | None = None,
    ) -> None:
        task.status = status
        task.failure_code = failure_code
        if workflow_definition:
            task.workflow_definition = workflow_definition
        last_snapshot = None
        for index, step in enumerate(worker_steps, start=1):
            semantic = str(step.get("semanticAction") or step.get("action") or "unknown")
            target = step.get("selector") or step.get("ref")
            postcondition = step.get("postcondition") or {}
            row = RpaBrowserStep(
                id=f"{task.id}:{index}",
                task_id=task.id,
                sequence=index,
                action=semantic[:40],
                status="succeeded" if step.get("ok") else "failed",
                target_hash=_digest(target)[:32] if target else None,
                snapshot_id=str(step.get("snapshotId") or "") or None,
                navigation_version=step.get("navigationVersion"),
                failure_code=str(step.get("failureCode") or "") or None,
                postcondition_passed=postcondition.get("passed"),
                duration_ms=int(step.get("durationMs") or 0),
                metadata_={
                    "deduplicated": bool(step.get("deduplicated")),
                    "timedOut": bool(step.get("timedOut")),
                },
            )
            self.session.add(row)
            if row.snapshot_id:
                last_snapshot = {"snapshotId": row.snapshot_id, "navigationVersion": row.navigation_version}
        checkpoint_state = {
            "status": status,
            "lastSnapshot": last_snapshot,
            "nextSequence": len(worker_steps) + 1,
            "failureCode": failure_code,
        }
        checkpoint = RpaBrowserCheckpoint(
            id=f"{task.id}:checkpoint:{len(worker_steps)}",
            task_id=task.id,
            sequence=len(worker_steps),
            state=checkpoint_state,
            resumable=status in {"partial", "waiting_login", "recovering"},
        )
        task.checkpoint = checkpoint_state
        self.session.add(checkpoint)
        await self.session.flush()

    async def get_owned(self, task_id: str, *, workspace_id: str, actor_user_id: str) -> RpaBrowserTask | None:
        result = await self.session.execute(
            select(RpaBrowserTask)
            .options(
                selectinload(RpaBrowserTask.steps),
                selectinload(RpaBrowserTask.checkpoints),
            )
            .where(
                RpaBrowserTask.id == task_id,
                RpaBrowserTask.workspace_id == workspace_id,
                RpaBrowserTask.actor_user_id == actor_user_id,
            )
        )
        return result.scalar_one_or_none()

    async def cancel_owned(self, task_id: str, *, workspace_id: str, actor_user_id: str) -> RpaBrowserTask | None:
        task = await self.get_owned(task_id, workspace_id=workspace_id, actor_user_id=actor_user_id)
        if task is None:
            return None
        task.status = "cancelled"
        task.failure_code = "user_cancelled"
        await self.session.flush()
        return task

    async def expire_stale(self, *, older_than_seconds: int = 900) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=max(60, older_than_seconds))
        result = await self.session.execute(
            update(RpaBrowserTask)
            .where(RpaBrowserTask.status.in_(("running", "recovering")), RpaBrowserTask.updated_at < cutoff)
            .values(status="expired", failure_code="session_lost")
        )
        await self.session.flush()
        return int(result.rowcount or 0)

    async def stability_metrics(self, *, workspace_id: str) -> dict[str, Any]:
        result = await self.session.execute(
            select(RpaBrowserTask.status, RpaBrowserTask.failure_code, func.count(RpaBrowserTask.id))
            .where(RpaBrowserTask.workspace_id == workspace_id)
            .group_by(RpaBrowserTask.status, RpaBrowserTask.failure_code)
        )
        groups = [
            {"status": status, "failureCode": failure_code, "count": int(count)}
            for status, failure_code, count in result.all()
        ]
        total = sum(group["count"] for group in groups)
        succeeded = sum(group["count"] for group in groups if group["status"] == "succeeded")
        return {
            "total": total,
            "succeeded": succeeded,
            "successRate": round(succeeded / total, 4) if total else None,
            "groups": groups,
        }
