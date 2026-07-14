"""Workflow 运行记录仓储。"""

from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.workflow_run import WorkflowRun, WorkflowStepRun

logger = get_logger("repo.workflow_run")


class WorkflowRunRepository:
    _schema_checked = False

    def __init__(self, session: AsyncSession):
        self._session = session

    async def create_with_steps(self, run: dict, tenant_id: str | None = None) -> WorkflowRun:
        await self._ensure_schema()
        row = WorkflowRun(
            id=run["id"],
            workflow_id=run["workflowId"],
            workflow_name=run.get("workflowName", ""),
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

    async def list_by_workflow(self, workflow_id: str, limit: int = 20, tenant_id: str | None = None) -> list[WorkflowRun]:
        await self._ensure_schema()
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

    async def get(self, run_id: str, tenant_id: str | None = None) -> WorkflowRun | None:
        await self._ensure_schema()
        stmt = select(WorkflowRun).where(WorkflowRun.id == run_id)
        if tenant_id:
            stmt = stmt.where(WorkflowRun.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_steps(self, run_id: str) -> list[WorkflowStepRun]:
        await self._ensure_schema()
        stmt = (
            select(WorkflowStepRun)
            .where(WorkflowStepRun.run_id == run_id)
            .order_by(WorkflowStepRun.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def _ensure_schema(self) -> None:
        if WorkflowRunRepository._schema_checked:
            return

        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS workflow_runs (
                    id VARCHAR(64) PRIMARY KEY,
                    workflow_id VARCHAR(64) NOT NULL,
                    workflow_name VARCHAR(200) DEFAULT '',
                    input TEXT DEFAULT '',
                    output TEXT DEFAULT '',
                    status VARCHAR(20) DEFAULT 'pending',
                    steps JSONB DEFAULT '[]'::jsonb,
                    trace_spans JSONB DEFAULT '[]'::jsonb,
                    trace_summary JSONB DEFAULT '{}'::jsonb,
                    model VARCHAR(100) DEFAULT '',
                    tokens INTEGER DEFAULT 0,
                    duration_ms INTEGER DEFAULT 0,
                    tenant_id VARCHAR(100),
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                )
                """
            )
        )
        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS workflow_step_runs (
                    id VARCHAR(100) PRIMARY KEY,
                    run_id VARCHAR(64) NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
                    workflow_id VARCHAR(64) NOT NULL,
                    node_id VARCHAR(64) NOT NULL,
                    node_title VARCHAR(200) DEFAULT '',
                    node_type VARCHAR(50) DEFAULT '',
                    status VARCHAR(20) DEFAULT 'pending',
                    input TEXT DEFAULT '',
                    output TEXT DEFAULT '',
                    error TEXT DEFAULT '',
                    duration_ms INTEGER DEFAULT 0,
                    data JSONB DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                )
                """
            )
        )

        for ddl in (
            "ALTER TABLE workflow_runs ALTER COLUMN id TYPE VARCHAR(64)",
            "ALTER TABLE workflow_runs ALTER COLUMN workflow_id TYPE VARCHAR(128)",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS workflow_name VARCHAR(200) DEFAULT ''",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS input TEXT DEFAULT ''",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS output TEXT DEFAULT ''",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS status VARCHAR(20) DEFAULT 'pending'",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS steps JSONB DEFAULT '[]'::jsonb",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS trace_spans JSONB DEFAULT '[]'::jsonb",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS trace_summary JSONB DEFAULT '{}'::jsonb",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS model VARCHAR(100) DEFAULT ''",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS tokens INTEGER DEFAULT 0",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS duration_ms INTEGER DEFAULT 0",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(100)",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW()",
            "ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()",
            "ALTER TABLE workflow_step_runs ALTER COLUMN id TYPE VARCHAR(160)",
            "ALTER TABLE workflow_step_runs ALTER COLUMN run_id TYPE VARCHAR(64)",
            "ALTER TABLE workflow_step_runs ALTER COLUMN workflow_id TYPE VARCHAR(128)",
            "ALTER TABLE workflow_step_runs ALTER COLUMN node_id TYPE VARCHAR(128)",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS input TEXT DEFAULT ''",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS output TEXT DEFAULT ''",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS error TEXT DEFAULT ''",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS duration_ms INTEGER DEFAULT 0",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS data JSONB DEFAULT '{}'::jsonb",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW()",
            "ALTER TABLE workflow_step_runs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()",
        ):
            await self._session.execute(text(ddl))

        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_workflow_runs_workflow_id ON workflow_runs(workflow_id)"))
        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_run_id ON workflow_step_runs(run_id)"))
        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_workflow_id ON workflow_step_runs(workflow_id)"))
        await self._session.execute(text("CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_node_id ON workflow_step_runs(node_id)"))
        WorkflowRunRepository._schema_checked = True
