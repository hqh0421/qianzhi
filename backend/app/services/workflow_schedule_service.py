from __future__ import annotations

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.workflow import Workflow
from app.models.workflow_run import WorkflowRun
from app.models.workflow_schedule import WorkflowSchedule
from app.services import workflow_service
from app.services.model_service import ModelConfigService

logger = get_logger("workflow.schedule")
VALID_TYPES = {"interval", "daily", "weekly"}


def calculate_next_run(
    *,
    schedule_type: str,
    now: datetime,
    timezone: str,
    interval_minutes: int | None = None,
    time_of_day: str | None = None,
    weekdays: list[int] | None = None,
) -> datetime:
    if schedule_type not in VALID_TYPES:
        raise ValueError("调度类型必须是 interval、daily 或 weekly")
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("无效时区") from exc
    now = now.astimezone(UTC)
    if schedule_type == "interval":
        if interval_minutes is None or not 1 <= interval_minutes <= 10080:
            raise ValueError("间隔分钟数必须在 1 到 10080 之间")
        return now + timedelta(minutes=interval_minutes)
    try:
        hour, minute = map(int, (time_of_day or "").split(":"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except ValueError as exc:
        raise ValueError("执行时间必须使用 HH:MM 格式") from exc
    local_now = now.astimezone(zone)
    allowed = set(range(7)) if schedule_type == "daily" else set(weekdays or [])
    if not allowed or any(day not in range(7) for day in allowed):
        raise ValueError("每周调度至少选择一个有效星期")
    for offset in range(8):
        day = local_now.date() + timedelta(days=offset)
        candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
        if candidate.weekday() in allowed and candidate > local_now:
            return candidate.astimezone(UTC)
    raise ValueError("无法计算下次执行时间")


def serialize_schedule(row: WorkflowSchedule) -> dict:
    def iso(value: datetime | None) -> str | None:
        return value.isoformat() if value else None

    return {
        "id": row.id,
        "workflowId": row.workflow_id,
        "sourceNodeId": row.source_node_id,
        "name": row.name,
        "enabled": row.enabled,
        "scheduleType": row.schedule_type,
        "intervalMinutes": row.interval_minutes,
        "timeOfDay": row.time_of_day,
        "weekdays": row.weekdays or [],
        "timezone": row.timezone,
        "inputs": row.inputs or {},
        "nextRunAt": iso(row.next_run_at),
        "lastRunAt": iso(row.last_run_at),
        "lastRunId": row.last_run_id,
        "lastStatus": row.last_status,
        "lastError": row.last_error,
        "recentRuns": row.recent_runs or [],
        "createdAt": iso(row.created_at),
        "updatedAt": iso(row.updated_at),
    }


class WorkflowScheduleService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list(self, workspace_id: str, workflow_id: str) -> list[WorkflowSchedule]:
        result = await self.session.execute(
            select(WorkflowSchedule)
            .where(
                WorkflowSchedule.workspace_id == workspace_id,
                WorkflowSchedule.workflow_id == workflow_id,
            )
            .order_by(WorkflowSchedule.created_at.desc())
        )
        return list(result.scalars())

    async def list_summaries(self, workspace_id: str, workflow_id: str) -> list[dict]:
        """Read worker outcomes in one scoped query, without mutating the schedule history."""
        summaries = [serialize_schedule(row) for row in await self.list(workspace_id, workflow_id)]
        pending = {
            item["runId"]
            for summary in summaries
            for item in summary["recentRuns"]
            if item.get("runId") and item.get("status") == "queued"
        }
        if not pending:
            return summaries
        result = await self.session.execute(
            select(WorkflowRun.id, WorkflowRun.status).where(
                WorkflowRun.tenant_id == workspace_id,
                WorkflowRun.workflow_id == workflow_id,
                WorkflowRun.invocation_source == "schedule",
                WorkflowRun.id.in_(pending),
            )
        )
        statuses = dict(result.all())
        for summary in summaries:
            summary["lastStatus"] = statuses.get(summary["lastRunId"], summary["lastStatus"])
            summary["recentRuns"] = [
                {**item, "status": statuses[item["runId"]]} if item.get("runId") in statuses else item
                for item in summary["recentRuns"]
            ]
        return summaries

    async def create(
        self, *, workspace_id: str, workflow_id: str, actor_id: str | None, data: dict
    ) -> WorkflowSchedule:
        workflow = await self.session.scalar(
            select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == workspace_id)
        )
        if workflow is None:
            raise ValueError("工作流不存在")
        row = WorkflowSchedule(
            id=f"wfs_{uuid.uuid4().hex}",
            workspace_id=workspace_id,
            workflow_id=workflow_id,
            created_by=actor_id,
            **self._values(data),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def update(
        self, workspace_id: str, workflow_id: str, schedule_id: str, data: dict
    ) -> WorkflowSchedule | None:
        row = await self._get(workspace_id, workflow_id, schedule_id)
        if row is None:
            return None
        if row.source_node_id:
            raise ValueError("画布节点托管的计划请在工作流画布中修改")
        merged = {
            "name": row.name,
            "enabled": row.enabled,
            "schedule_type": row.schedule_type,
            "interval_minutes": row.interval_minutes,
            "time_of_day": row.time_of_day,
            "weekdays": row.weekdays,
            "timezone": row.timezone,
            "inputs": row.inputs,
        }
        merged.update({key: value for key, value in data.items() if value is not None})
        values = self._values(merged)
        for key, value in values.items():
            setattr(row, key, value)
        await self.session.flush()
        return row

    async def delete(self, workspace_id: str, workflow_id: str, schedule_id: str) -> bool:
        row = await self._get(workspace_id, workflow_id, schedule_id)
        if row is None:
            return False
        if row.source_node_id:
            raise ValueError("画布节点托管的计划请删除对应的定时触发节点")
        await self.session.delete(row)
        return True

    async def _get(self, workspace_id: str, workflow_id: str, schedule_id: str):
        return await self.session.scalar(
            select(WorkflowSchedule).where(
                WorkflowSchedule.id == schedule_id,
                WorkflowSchedule.workspace_id == workspace_id,
                WorkflowSchedule.workflow_id == workflow_id,
            )
        )

    def _values(self, data: dict) -> dict:
        schedule_type = data.get("schedule_type") or data.get("scheduleType")
        timezone = data.get("timezone") or "Asia/Shanghai"
        enabled = bool(data.get("enabled", True))
        interval = data.get("interval_minutes", data.get("intervalMinutes"))
        time_of_day = data.get("time_of_day", data.get("timeOfDay"))
        weekdays = data.get("weekdays") or []
        next_run = (
            calculate_next_run(
                schedule_type=schedule_type,
                now=datetime.now(UTC),
                timezone=timezone,
                interval_minutes=interval,
                time_of_day=time_of_day,
                weekdays=weekdays,
            )
            if enabled
            else None
        )
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("计划名称不能为空")
        return {
            "name": name,
            "enabled": enabled,
            "schedule_type": schedule_type,
            "interval_minutes": interval,
            "time_of_day": time_of_day,
            "weekdays": weekdays,
            "timezone": timezone,
            "inputs": data.get("inputs") or {},
            "next_run_at": next_run,
        }

    async def sync_declarative_nodes(
        self,
        *,
        workspace_id: str,
        workflow: dict,
        actor_id: str | None = None,
    ) -> list[WorkflowSchedule]:
        """Synchronize canvas schedule triggers without touching manual schedules."""
        workflow_id = str(workflow.get("id") or "").strip()
        nodes = [
            node for node in (workflow.get("nodes") or [])
            if isinstance(node, dict) and node.get("type") == "schedule_trigger" and node.get("enabled", True)
        ]
        result = await self.session.execute(
            select(WorkflowSchedule).where(
                WorkflowSchedule.workspace_id == workspace_id,
                WorkflowSchedule.workflow_id == workflow_id,
                WorkflowSchedule.source_node_id.is_not(None),
            )
        )
        existing = {str(row.source_node_id): row for row in result.scalars()}
        synced: list[WorkflowSchedule] = []
        retained: set[str] = set()
        for node in nodes:
            node_id = str(node.get("id") or "").strip()
            if not node_id:
                continue
            retained.add(node_id)
            config = node.get("config") if isinstance(node.get("config"), dict) else {}
            data = {
                **config,
                "name": str(config.get("name") or node.get("title") or "定时触发"),
            }
            values = self._values(data)
            row = existing.get(node_id)
            if row is None:
                digest = hashlib.sha256(f"{workflow_id}:{node_id}".encode()).hexdigest()[:40]
                row = WorkflowSchedule(
                    id=f"wfsn_{digest}",
                    workspace_id=workspace_id,
                    workflow_id=workflow_id,
                    source_node_id=node_id,
                    created_by=actor_id,
                    **values,
                )
                self.session.add(row)
            else:
                for key, value in values.items():
                    setattr(row, key, value)
            synced.append(row)
        for node_id, row in existing.items():
            if node_id not in retained:
                await self.session.delete(row)
        await self.session.flush()
        return synced


def _advance_schedule(row: WorkflowSchedule, now: datetime) -> None:
    row.next_run_at = calculate_next_run(
        schedule_type=row.schedule_type,
        now=now,
        timezone=row.timezone,
        interval_minutes=row.interval_minutes,
        time_of_day=row.time_of_day,
        weekdays=row.weekdays,
    )


def _record_schedule_run(row: WorkflowSchedule, now: datetime) -> None:
    row.last_run_at = now
    row.recent_runs = [
        {"runId": row.last_run_id, "status": row.last_status, "triggeredAt": now.isoformat(), "error": row.last_error},
        *(row.recent_runs or []),
    ][:10]


async def _enqueue_due_schedules(now: datetime) -> int:
    """A failed admission leaves that occurrence due; another schedule can still proceed."""
    due = (WorkflowSchedule.enabled.is_(True), WorkflowSchedule.next_run_at <= now)
    async with session_factory.create_session() as scan:
        schedule_ids = list((await scan.execute(select(WorkflowSchedule.id).where(*due))).scalars())
    admitted = 0
    for schedule_id in schedule_ids:
        async with session_factory.create_session() as session:
            try:
                row = await session.scalar(
                    select(WorkflowSchedule)
                    .where(WorkflowSchedule.id == schedule_id, *due)
                    .with_for_update(skip_locked=True)
                )
                if row is None:
                    continue
                # Different schedulers may tick at different times for the same due occurrence.
                occurrence = row.next_run_at.astimezone(UTC).isoformat()
                key = f"schedule:{row.workspace_id}:{row.workflow_id}:{row.id}:{occurrence}"
                run_id = f"wfr_{uuid.uuid5(uuid.NAMESPACE_URL, key).hex}"
                _advance_schedule(row, now)
                result = await workflow_service.enqueue_workflow_run(
                    row.workflow_id,
                    "",
                    workspace_id=row.workspace_id,
                    actor_user_id=row.created_by,
                    input_variables=row.inputs,
                    invocation_source="schedule",
                    run_id=run_id,
                    transaction=session,
                )
                row.last_run_id, row.last_status, row.last_error = result["id"], result["status"], ""
                _record_schedule_run(row, now)
                await session.commit()
                admitted += 1
            except Exception:
                await session.rollback()
                logger.exception("Schedule admission failed; occurrence remains due: schedule_id=%s", schedule_id)
    return admitted


async def run_due_schedules_once(now: datetime | None = None) -> int:
    now = (now or datetime.now(UTC)).astimezone(UTC)
    if settings.workflow_execution_mode == "queued":
        return await _enqueue_due_schedules(now)
    claim_session = session_factory.create_session()
    try:
        rows = list(
            (
                await claim_session.execute(
                    select(WorkflowSchedule).where(
                        WorkflowSchedule.enabled.is_(True),
                        WorkflowSchedule.next_run_at <= now,
                    )
                )
            ).scalars()
        )
        for row in rows:
            _advance_schedule(row, now)
        schedule_ids = [row.id for row in rows]
        await claim_session.commit()
    finally:
        await claim_session.close()

    for schedule_id in schedule_ids:
        session = session_factory.create_session()
        try:
            row = await session.get(WorkflowSchedule, schedule_id)
            if row is None or not row.enabled:
                continue
            try:
                config = await ModelConfigService(session).get_config(row.workspace_id)
                result = await workflow_service.run_workflow(
                    row.workflow_id,
                    "",
                    workspace_id=row.workspace_id,
                    model_config=config,
                    session=session,
                    input_variables=row.inputs,
                    actor_user_id=row.created_by,
                    invocation_source="schedule",
                )
                row.last_run_id, row.last_status, row.last_error = result.get("id"), result.get("status"), ""
            except Exception as exc:
                await session.rollback()
                row = await session.get(WorkflowSchedule, row.id)
                if row is None:
                    continue
                row.last_status, row.last_error = "failed", str(exc)[:2000]
                logger.exception("Scheduled workflow failed: schedule_id=%s", row.id)
            _record_schedule_run(row, now)
            await session.commit()
        finally:
            await session.close()
    return len(schedule_ids)


async def scheduler_loop() -> None:
    while True:
        try:
            await run_due_schedules_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Workflow schedule tick failed")
        await asyncio.sleep(30)
