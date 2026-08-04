"""Workflow 运行记录仓储。"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.workflow_run import WorkflowRun, WorkflowStepRun

logger = get_logger("repo.workflow_run")


class WorkflowRunRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def create_with_steps(self, run: dict, tenant_id: str | None = None) -> WorkflowRun:
        row = WorkflowRun(
            id=run["id"],
            workflow_id=run["workflowId"],
            workflow_name=run.get("workflowName", ""),
            workflow_hash=run.get("workflowHash") or None,
            target_node_id=run.get("targetNodeId") or None,
            invocation_source=run.get("invocationSource") or "platform",
            input=run.get("input", ""),
            output=run.get("output", ""),
            status=run.get("status", "pending"),
            steps=run.get("steps", []),
            trace_spans=run.get("traceSpans", []),
            trace_summary=run.get("traceSummary", {}),
            model=run.get("model", ""),
            tokens=int(run.get("tokens", 0)),
            duration_ms=int(run.get("durationMs", 0)),
            tenant_id=tenant_id,
            actor_user_id=run.get("actorUserId"),
            approval_id=run.get("approvalId"),
            approval_status=run.get("approvalStatus"),
            approval_key=run.get("approvalKey"),
            approval_expires_at=run.get("approvalExpiresAt"),
            checkpoint=run.get("checkpoint", {}),
        )
        self._session.add(row)
        await self._session.flush()

        for index, step in enumerate(run.get("steps", []), start=1):
            self._session.add(
                WorkflowStepRun(
                    id=f"{run['id']}_{index}_{step.get('nodeId', 'node')}",
                    run_id=run["id"],
                    workflow_id=run["workflowId"],
                    node_id=step.get("nodeId", ""),
                    node_title=step.get("title", ""),
                    node_type=step.get("type", ""),
                    status=step.get("status", "pending"),
                    input=run.get("input", ""),
                    output=step.get("output", ""),
                    error=step.get("error", ""),
                    duration_ms=int(step.get("durationMs", 0) or 0),
                    data=step,
                )
            )
        await self._session.flush()
        logger.info("Workflow run persisted: id=%s steps=%d", run["id"], len(run.get("steps", [])))
        return row

    async def update_run(self, run: WorkflowRun, payload: dict) -> WorkflowRun:
        """Update a paused or completed run without inserting a duplicate row."""
        def value_or_current(key: str, current):
            return payload[key] if key in payload else current

        for field, value in {
            "output": payload.get("output", ""),
            "status": payload.get("status", run.status),
            "steps": payload.get("steps", []),
            "trace_spans": payload.get("traceSpans", []),
            "trace_summary": payload.get("traceSummary", {}),
            "tokens": int(payload.get("tokens", 0)),
            "duration_ms": int(payload.get("durationMs", 0)),
            "approval_id": payload.get("approvalId", run.approval_id),
            "approval_status": value_or_current("approvalStatus", run.approval_status),
            "approval_key": value_or_current("approvalKey", run.approval_key),
            "approval_expires_at": value_or_current("approvalExpiresAt", run.approval_expires_at),
            "checkpoint": value_or_current("checkpoint", run.checkpoint),
        }.items():
            setattr(run, field, value)
        await self._session.flush()
        return run

    async def list_by_workflow(
        self, workflow_id: str, limit: int = 20, tenant_id: str | None = None
    ) -> list[WorkflowRun]:
        stmt = (
            select(WorkflowRun)
            .where(WorkflowRun.workflow_id == workflow_id)
            .order_by(WorkflowRun.created_at.desc())
            .limit(limit)
        )
        if tenant_id:
            stmt = stmt.where(WorkflowRun.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_all(
        self,
        *,
        limit: int = 50,
        tenant_id: str | None = None,
        workflow_id: str | None = None,
        status: str | None = None,
        search: str | None = None,
        sort: str = "created_at",
        order: str = "desc",
    ) -> list[WorkflowRun]:
        stmt = select(WorkflowRun)
        if tenant_id:
            stmt = stmt.where(WorkflowRun.tenant_id == tenant_id)
        if workflow_id:
            stmt = stmt.where(WorkflowRun.workflow_id == workflow_id)
        if status:
            stmt = stmt.where(WorkflowRun.status == status)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    WorkflowRun.workflow_name.ilike(pattern),
                    WorkflowRun.input.ilike(pattern),
                    WorkflowRun.output.ilike(pattern),
                    WorkflowRun.model.ilike(pattern),
                )
            )

        sort_column = {
            "created_at": WorkflowRun.created_at,
            "duration_ms": WorkflowRun.duration_ms,
            "tokens": WorkflowRun.tokens,
            "workflow_name": WorkflowRun.workflow_name,
            "status": WorkflowRun.status,
        }.get(sort, WorkflowRun.created_at)
        stmt = stmt.order_by(sort_column.asc() if order == "asc" else sort_column.desc()).limit(limit)

        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get(self, run_id: str, tenant_id: str | None = None) -> WorkflowRun | None:
        stmt = select(WorkflowRun).where(WorkflowRun.id == run_id)
        if tenant_id:
            stmt = stmt.where(WorkflowRun.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def get_for_update(self, run_id: str, tenant_id: str | None = None) -> WorkflowRun | None:
        stmt = select(WorkflowRun).where(WorkflowRun.id == run_id).with_for_update()
        if tenant_id:
            stmt = stmt.where(WorkflowRun.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_steps(self, run_id: str) -> list[WorkflowStepRun]:
        stmt = (
            select(WorkflowStepRun).where(WorkflowStepRun.run_id == run_id).order_by(WorkflowStepRun.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
