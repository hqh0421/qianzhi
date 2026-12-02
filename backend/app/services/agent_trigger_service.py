"""常驻任务与事件触发（模块 17）：统一 Trigger 契约服务（FR-1）。

cron 调度词汇复用 workflow_schedules 口径（interval/daily/weekly + 时区 + 工作日，
FR-16 表单化不写表达式），下次触发时间计算直接复用 calculate_next_run——不建两套。
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_trigger import (
    BUDGET_REQUIRED_KEYS,
    TARGET_TYPES,
    TRIGGER_STATUS_ACTIVE,
    TRIGGER_TYPES,
    AgentTrigger,
)
from app.models.workflow import Workflow
from app.models.workspace_agent import WorkspaceAgent
from app.services.workflow_schedule_service import calculate_next_run

VALID_SCHEDULE_TYPES = {"interval", "daily", "weekly"}

# FR-2b：签名绑定时间戳，偏离服务器时间超过该窗口一律按重放拒绝（§6 不落业务数据）
WEBHOOK_SIGNATURE_TOLERANCE_SECONDS = 300


def verify_webhook_signature(
    *,
    secret: str,
    body: bytes,
    timestamp: str,
    signature: str,
    now: datetime | None = None,
) -> bool:
    """FR-2b：HMAC-SHA256(secret, ``f"{timestamp}.{body}"``) 十六进制常时比对。

    时间戳防重放：签名覆盖时间戳，偏离服务器时间超过 300 秒一律拒绝。
    校验不通过由调用方直接拒绝、不落业务数据（PRD §6）。
    """
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    if not secret or not signature:
        return False
    now_ts = int((now or datetime.now(UTC)).timestamp())
    if abs(now_ts - ts) > WEBHOOK_SIGNATURE_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


def validate_budget(budget: Any) -> dict[str, int]:
    """§7.2：未声明预算的 Trigger 不得保存——四项预算缺一不可且为正整数。

    FR-4 预算维度：最大步数 / 最大 token / 最长时长 / 最大工具调用次数；
    monthly_budget_runs（FR-10 月度预算）可选。
    """
    if not isinstance(budget, dict) or not budget:
        raise ValueError("预算必须为非空对象（§7.2：平台不允许无预算的常驻运行）")
    normalized: dict[str, int] = {}
    for key in BUDGET_REQUIRED_KEYS:
        value = budget.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"预算缺少 {key} 或不是正整数（§7.2：不允许无预算运行）")
        normalized[key] = value
    monthly = budget.get("monthly_budget_runs")
    if monthly is not None:
        if isinstance(monthly, bool) or not isinstance(monthly, int) or monthly <= 0:
            raise ValueError("monthly_budget_runs 必须为正整数")
        normalized["monthly_budget_runs"] = monthly
    return normalized


def validate_trigger_payload(
    *,
    trigger_type: str,
    name: str,
    target_type: str,
    target_id: str,
    budget: Any,
    schedule_type: str | None = None,
    interval_minutes: int | None = None,
    time_of_day: str | None = None,
    weekdays: list[int] | None = None,
    timezone_name: str = "Asia/Shanghai",
    event_type: str | None = None,
    event_filter: dict | None = None,
    input_mapping: dict | None = None,
    min_interval_seconds: int = 0,
    max_concurrency: int = 1,
    idempotency_window_seconds: int = 3600,
) -> dict[str, Any]:
    """按触发源类型校验并归一化 Trigger 字段；cron 源在此计算 next_run_at。"""
    if not name or not name.strip():
        raise ValueError("Trigger 名称不能为空")
    if trigger_type not in TRIGGER_TYPES:
        raise ValueError("trigger_type 必须是 cron、webhook 或 event")
    if target_type not in TARGET_TYPES:
        raise ValueError("target_type 必须是 agent 或 workflow")
    if not target_id:
        raise ValueError("目标不能为空")
    normalized_budget = validate_budget(budget)

    fields: dict[str, Any] = {
        "name": name.strip(),
        "trigger_type": trigger_type,
        "target_type": target_type,
        "target_id": target_id,
        "budget": normalized_budget,
        "event_filter": event_filter or {},
        "input_mapping": input_mapping or {},
        "min_interval_seconds": max(0, int(min_interval_seconds)),
        "max_concurrency": max(1, int(max_concurrency)),
        "idempotency_window_seconds": max(0, int(idempotency_window_seconds)),
        "timezone": timezone_name,
        "weekdays": weekdays or [],
    }

    if trigger_type == "cron":
        if schedule_type not in VALID_SCHEDULE_TYPES:
            raise ValueError("定时触发必须是 interval、daily 或 weekly")
        fields["schedule_type"] = schedule_type
        fields["interval_minutes"] = interval_minutes
        fields["time_of_day"] = time_of_day
        fields["next_run_at"] = calculate_next_run(
            schedule_type=schedule_type,
            now=datetime.now(UTC),
            timezone=timezone_name,
            interval_minutes=interval_minutes,
            time_of_day=time_of_day,
            weekdays=weekdays,
        )
    elif trigger_type == "webhook":
        if event_type:
            raise ValueError("webhook 触发不使用站内 event_type")
    else:  # event
        if not event_type:
            raise ValueError("站内事件触发必须声明 event_type")
        # FR-2c：期一事件类型闭集（与派发侧同一登记处，不给任意事件开口子）
        from app.services.agent_trigger_event_service import validate_event_type

        fields["event_type"] = validate_event_type(event_type)
        fields["event_filter"] = event_filter or {}
    return fields


def _target_workspace_id(row: Any) -> str | None:
    """Workflow 用 tenant_id、WorkspaceAgent 用 workspace_id——统一取归属工作区。"""
    return getattr(row, "workspace_id", None) or getattr(row, "tenant_id", None)


async def ensure_target_exists(
    session: AsyncSession, *, target_type: str, target_id: str, workspace_id: str
) -> None:
    model = Workflow if target_type == "workflow" else WorkspaceAgent
    row = await session.get(model, target_id)
    if row is None or _target_workspace_id(row) != workspace_id:
        # 与资源可见性同口径：不存在/不可见一律按不存在处理，不泄露存在性
        raise ValueError("目标不存在")


def serialize_trigger(row: AgentTrigger) -> dict[str, Any]:
    """API 序列化——webhook_secret 绝不回传（仅创建/轮换时返回一次）。"""

    def iso(value: datetime | None) -> str | None:
        return value.isoformat() if value else None

    return {
        "id": row.id,
        "workspaceId": row.workspace_id,
        "name": row.name,
        "triggerType": row.trigger_type,
        "enabled": row.enabled,
        "status": row.status,
        "pausedReason": row.paused_reason or "",
        "scheduleType": row.schedule_type,
        "intervalMinutes": row.interval_minutes,
        "timeOfDay": row.time_of_day,
        "weekdays": row.weekdays or [],
        "timezone": row.timezone,
        "nextRunAt": iso(row.next_run_at),
        "lastRunAt": iso(row.last_run_at),
        "lastRunId": row.last_run_id,
        "lastStatus": row.last_status,
        "lastError": row.last_error or "",
        "eventType": row.event_type,
        "eventFilter": row.event_filter or {},
        "targetType": row.target_type,
        "targetId": row.target_id,
        "inputMapping": row.input_mapping or {},
        "budget": row.budget or {},
        "minIntervalSeconds": row.min_interval_seconds,
        "maxConcurrency": row.max_concurrency,
        "idempotencyWindowSeconds": row.idempotency_window_seconds,
        "consecutiveFailures": row.consecutive_failures,
        "circuitPausedAt": iso(row.circuit_paused_at),
        "circuitLastError": row.circuit_last_error or "",
        "hasWebhookSecret": bool(row.webhook_secret),
        "createdAt": iso(row.created_at),
        "updatedAt": iso(row.updated_at),
    }


class AgentTriggerService:
    """统一 Trigger 契约的 CRUD 与生命周期（模块 17 FR-1）。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        workspace_id: str,
        *,
        actor_id: str | None,
        **payload: Any,
    ) -> tuple[AgentTrigger, str | None]:
        fields = validate_trigger_payload(
            trigger_type=payload.get("trigger_type", ""),
            name=payload.get("name", ""),
            target_type=payload.get("target_type", ""),
            target_id=payload.get("target_id", ""),
            budget=payload.get("budget"),
            schedule_type=payload.get("schedule_type"),
            interval_minutes=payload.get("interval_minutes"),
            time_of_day=payload.get("time_of_day"),
            weekdays=payload.get("weekdays"),
            timezone_name=payload.get("timezone", "Asia/Shanghai"),
            event_type=payload.get("event_type"),
            event_filter=payload.get("event_filter"),
            input_mapping=payload.get("input_mapping"),
            min_interval_seconds=payload.get("min_interval_seconds", 0),
            max_concurrency=payload.get("max_concurrency", 1),
            idempotency_window_seconds=payload.get("idempotency_window_seconds", 3600),
        )
        await ensure_target_exists(
            self.session,
            target_type=fields["target_type"],
            target_id=fields["target_id"],
            workspace_id=workspace_id,
        )
        webhook_secret: str | None = None
        if fields["trigger_type"] == "webhook":
            webhook_secret = secrets.token_urlsafe(32)
        trigger = AgentTrigger(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            enabled=True,
            status=TRIGGER_STATUS_ACTIVE,
            paused_reason="",
            last_error="",
            circuit_last_error="",
            webhook_secret=webhook_secret,
            created_by=actor_id,
            **fields,
        )
        self.session.add(trigger)
        await self.session.commit()
        await self.session.refresh(trigger)
        return trigger, webhook_secret

    async def list(
        self, workspace_id: str, *, offset: int = 0, limit: int = 50
    ) -> tuple[list[AgentTrigger], int]:
        total = len(
            (
                await self.session.execute(
                    select(AgentTrigger.id).where(AgentTrigger.workspace_id == workspace_id)
                )
            ).all()
        )
        rows = (
            (
                await self.session.execute(
                    select(AgentTrigger)
                    .where(AgentTrigger.workspace_id == workspace_id)
                    .order_by(AgentTrigger.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total

    async def get(self, workspace_id: str, trigger_id: str) -> AgentTrigger | None:
        row = await self.session.get(AgentTrigger, trigger_id)
        if row is None or row.workspace_id != workspace_id:
            return None
        return row

    async def update(self, workspace_id: str, trigger_id: str, **changes: Any) -> AgentTrigger | None:
        trigger = await self.get(workspace_id, trigger_id)
        if trigger is None:
            return None
        merged = {
            "trigger_type": trigger.trigger_type,
            "name": changes.get("name", trigger.name),
            "target_type": changes.get("target_type", trigger.target_type),
            "target_id": changes.get("target_id", trigger.target_id),
            "budget": changes.get("budget", trigger.budget),
            "schedule_type": changes.get("schedule_type", trigger.schedule_type),
            "interval_minutes": changes.get("interval_minutes", trigger.interval_minutes),
            "time_of_day": changes.get("time_of_day", trigger.time_of_day),
            "weekdays": changes.get("weekdays", trigger.weekdays),
            "timezone_name": changes.get("timezone", trigger.timezone),
            "event_type": changes.get("event_type", trigger.event_type),
            "event_filter": changes.get("event_filter", trigger.event_filter),
            "input_mapping": changes.get("input_mapping", trigger.input_mapping),
            "min_interval_seconds": changes.get(
                "min_interval_seconds", trigger.min_interval_seconds
            ),
            "max_concurrency": changes.get("max_concurrency", trigger.max_concurrency),
            "idempotency_window_seconds": changes.get(
                "idempotency_window_seconds", trigger.idempotency_window_seconds
            ),
        }
        fields = validate_trigger_payload(**merged)
        if fields["target_type"] != trigger.target_type or fields["target_id"] != trigger.target_id:
            await ensure_target_exists(
                self.session,
                target_type=fields["target_type"],
                target_id=fields["target_id"],
                workspace_id=workspace_id,
            )
        for key, value in fields.items():
            setattr(trigger, key, value)
        await self.session.commit()
        await self.session.refresh(trigger)
        return trigger

    async def delete(self, workspace_id: str, trigger_id: str) -> bool:
        trigger = await self.get(workspace_id, trigger_id)
        if trigger is None:
            return False
        await self.session.delete(trigger)
        await self.session.commit()
        return True

    async def set_enabled(
        self, workspace_id: str, trigger_id: str, *, enabled: bool, reason: str = ""
    ) -> AgentTrigger | None:
        trigger = await self.get(workspace_id, trigger_id)
        if trigger is None:
            return None
        trigger.enabled = enabled
        trigger.paused_reason = "" if enabled else reason
        if enabled:
            # 恢复时清熔断计数并重算下次触发
            trigger.consecutive_failures = 0
            trigger.circuit_paused_at = None
            trigger.status = TRIGGER_STATUS_ACTIVE
            if trigger.trigger_type == "cron":
                trigger.next_run_at = calculate_next_run(
                    schedule_type=trigger.schedule_type,
                    now=datetime.now(UTC),
                    timezone=trigger.timezone,
                    interval_minutes=trigger.interval_minutes,
                    time_of_day=trigger.time_of_day,
                    weekdays=trigger.weekdays,
                )
        await self.session.commit()
        await self.session.refresh(trigger)
        return trigger

    async def rotate_webhook_secret(self, workspace_id: str, trigger_id: str) -> tuple[AgentTrigger, str] | None:
        """§7.4：webhook 密钥泄露可单独轮换；新密钥仅本次响应返回一次。"""
        trigger = await self.get(workspace_id, trigger_id)
        if trigger is None or trigger.trigger_type != "webhook":
            return None
        secret = secrets.token_urlsafe(32)
        trigger.webhook_secret = secret
        await self.session.commit()
        await self.session.refresh(trigger)
        return trigger, secret
