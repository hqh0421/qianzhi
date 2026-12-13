"""计划一等数据结构服务（AgentOS 阶段一，v3.0）：生成/批准/钉住/审计投影。

状态机即规范（AgentPlan.PLAN_STATUS_TRANSITIONS）：draft→approved（计划
最小面的批准动作）→pinned（钉住保存，供定时/触发确定性复跑）→retired；
draft 亦可直接 retired。draft 版本化全保留（审计视图需要历史，不覆盖）。

审计视图 = 计划版本 × agent_events 事件流投影（18/FR-10 v2.0 结论：事件流
为审计视图数据源）——只读，回答「谁在何时按哪个计划版本执行了什么」。
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.agent_plan import (
    PLAN_STATUS_APPROVED,
    PLAN_STATUS_DRAFT,
    PLAN_STATUS_PINNED,
    PLAN_STATUS_RETIRED,
    PLAN_STATUS_TRANSITIONS,
    AgentPlan,
)
from app.models.agent_trigger import AgentTriggerRun
from app.models.conversation import Conversation, ConversationMessage
from app.services.agent_event_store import replay_agent_events

logger = get_logger("service.agent_plan")

_MAX_STEPS = 8  # write_todos 契约：1-8 步


class PlanStatusError(ValueError):
    """非法状态迁移（状态机即规范）。"""


class DeliveryReviewConflictError(ValueError):
    """The delivery cannot be reviewed with this version or decision."""


def _normalize_steps(raw: Any) -> list[dict[str, Any]]:
    """write_todos 契约形态归一：[{step, activeForm, status}]，1-8 步。"""
    if not isinstance(raw, list) or not (1 <= len(raw) <= _MAX_STEPS):
        raise ValueError(f"计划步骤必须是 1-{_MAX_STEPS} 步的列表")
    steps: list[dict[str, Any]] = []
    for index, item in enumerate(raw, start=1):
        if isinstance(item, str):
            steps.append({"step": index, "content": item.strip()[:500], "status": "pending"})
            continue
        if not isinstance(item, dict):
            raise ValueError("计划步骤必须是字符串或对象")
        content = str(item.get("content") or item.get("step") or "").strip()
        if not content:
            raise ValueError(f"第 {index} 步内容为空")
        steps.append(
            {
                "step": index,
                "content": content[:500],
                "activeForm": str(item.get("activeForm") or "")[:200],
                "status": str(item.get("status") or "pending"),
            }
        )
    return steps


def _plan_title(steps: list[dict[str, Any]]) -> str:
    first = str((steps[0] or {}).get("content") or "") if steps else ""
    return first[:200]


async def record_plan(
    *,
    workspace_id: str,
    conversation_id: str | None,
    thread_id: str | None,
    source_run_id: str | None,
    steps: Any,
    actor_user_id: str | None = None,
    now: datetime | None = None,
) -> AgentPlan:
    """生成态落行：模型计划持久化为一等行（draft，revision 单调递增，全保留）。"""
    normalized = _normalize_steps(steps)
    now = now or datetime.now(UTC)
    async with session_factory.create_session() as session:
        if conversation_id:
            current_max = (
                await session.execute(
                    select(func.max(AgentPlan.plan_revision)).where(
                        AgentPlan.workspace_id == workspace_id,
                        AgentPlan.conversation_id == conversation_id,
                    )
                )
            ).scalar_one()
        else:
            current_max = (
                await session.execute(
                    select(func.max(AgentPlan.plan_revision)).where(
                        AgentPlan.workspace_id == workspace_id,
                        AgentPlan.conversation_id.is_(None),
                    )
                )
            ).scalar_one()
        plan = AgentPlan(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            thread_id=thread_id,
            source_run_id=source_run_id,
            plan_revision=int(current_max or 0) + 1,
            status=PLAN_STATUS_DRAFT,
            title=_plan_title(normalized),
            steps=normalized,
            created_by=actor_user_id,
        )
        session.add(plan)
        await session.commit()
        logger.info(
            "Plan recorded: plan=%s revision=%s steps=%d conversation=%s",
            plan.id,
            plan.plan_revision,
            len(normalized),
            conversation_id,
        )
        return plan


async def _transition(
    workspace_id: str,
    plan_id: str,
    target: str,
    *,
    actor_user_id: str | None,
    pinned_schedule: dict[str, Any] | None = None,
) -> AgentPlan | None:
    async with session_factory.create_session() as session:
        plan = await session.get(AgentPlan, plan_id)
        if plan is None or plan.workspace_id != workspace_id:
            return None
        if not plan.can_transition_to(target):
            raise PlanStatusError(
                f"计划状态迁移非法：{plan.status} → {target}（允许：{PLAN_STATUS_TRANSITIONS[plan.status]}）"
            )
        plan.status = target
        if target == PLAN_STATUS_PINNED:
            plan.pinned_schedule = pinned_schedule or {}
        plan.updated_at = datetime.now(UTC)
        await session.commit()
        await session.refresh(plan)
        logger.info("Plan %s -> %s: plan=%s actor=%s", plan.status, target, plan_id, actor_user_id)
        return plan


async def approve_plan(
    workspace_id: str, plan_id: str, *, actor_user_id: str | None = None
) -> AgentPlan | None:
    """批准（计划最小面）：draft → approved。"""
    return await _transition(
        workspace_id, plan_id, PLAN_STATUS_APPROVED, actor_user_id=actor_user_id
    )


async def pin_plan(
    workspace_id: str,
    plan_id: str,
    *,
    actor_user_id: str | None = None,
    schedule: dict[str, Any] | None = None,
) -> AgentPlan | None:
    """钉住（工作流新语义 = 被钉住的计划）：approved → pinned + 调度规格。"""
    return await _transition(
        workspace_id,
        plan_id,
        PLAN_STATUS_PINNED,
        actor_user_id=actor_user_id,
        pinned_schedule=schedule,
    )


async def retire_plan(
    workspace_id: str, plan_id: str, *, actor_user_id: str | None = None
) -> AgentPlan | None:
    return await _transition(
        workspace_id, plan_id, PLAN_STATUS_RETIRED, actor_user_id=actor_user_id
    )


async def get_plan(workspace_id: str, plan_id: str) -> AgentPlan | None:
    async with session_factory.create_session() as session:
        plan = await session.get(AgentPlan, plan_id)
        if plan is None or plan.workspace_id != workspace_id:
            return None
        session.expunge(plan)
        return plan


async def list_plans(
    workspace_id: str,
    *,
    conversation_id: str | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[AgentPlan], int]:
    """计划列表（新→旧，版本化全保留）。"""
    async with session_factory.create_session() as session:
        conditions = [AgentPlan.workspace_id == workspace_id]
        if conversation_id:
            conditions.append(AgentPlan.conversation_id == conversation_id)
        if status:
            conditions.append(AgentPlan.status == status)
        total = (
            await session.execute(
                select(func.count()).select_from(AgentPlan).where(*conditions)
            )
        ).scalar_one()
        rows = (
            (
                await session.execute(
                    select(AgentPlan)
                    .where(*conditions)
                    .order_by(AgentPlan.plan_revision.desc(), AgentPlan.created_at.desc())
                    .offset(max(0, offset))
                    .limit(max(1, min(limit, 200)))
                )
            )
            .scalars()
            .all()
        )
        return list(rows), int(total)


async def plan_audit_view(workspace_id: str, plan_id: str, *, limit: int = 200) -> dict | None:
    """审计视图投影：计划版本 × 事件流（只读）。

    回答「谁在何时按哪个计划版本执行了什么」——事件流按会话游标拉取，
    plan 行提供版本锚（18/FR-10 v2.0：读路径投影，不改写路径）。
    """
    plan = await get_plan(workspace_id, plan_id)
    if plan is None:
        return None
    events: list[dict[str, Any]] = []
    if plan.conversation_id:
        async with session_factory.create_session() as session:
            replay = await replay_agent_events(
                session,
                workspace_id=workspace_id,
                conversation_id=plan.conversation_id,
                after_id=0,
                limit=max(1, min(limit, 500)),
            )
        if replay is not None:
            page, _cursor, _more = replay
            events = [
                {
                    "eventType": row.event_type,
                    "phase": row.phase,
                    "status": row.status,
                    "name": row.name,
                    "createdAt": row.created_at.isoformat() if row.created_at else None,
                }
                for row in page
            ]
    return {
        "planId": plan.id,
        "planRevision": plan.plan_revision,
        "status": plan.status,
        "title": plan.title,
        "steps": plan.steps,
        "conversationId": plan.conversation_id,
        "threadId": plan.thread_id,
        "sourceRunId": plan.source_run_id,
        "createdAt": plan.created_at.isoformat() if plan.created_at else None,
        "events": events,
    }


def serialize_plan(plan: AgentPlan) -> dict[str, Any]:
    return {
        "id": plan.id,
        "workspaceId": plan.workspace_id,
        "conversationId": plan.conversation_id,
        "threadId": plan.thread_id,
        "sourceRunId": plan.source_run_id,
        "planRevision": plan.plan_revision,
        "status": plan.status,
        "title": plan.title,
        "steps": plan.steps or [],
        "pinnedSchedule": plan.pinned_schedule,
        "createdBy": plan.created_by,
        "createdAt": plan.created_at.isoformat() if plan.created_at else None,
        "updatedAt": plan.updated_at.isoformat() if plan.updated_at else None,
    }


# ── V30-WP-PLAN-4/5：版本线与钉住运行投影（只读数据面）──────────────────


def canonical_content_hash(plan: AgentPlan) -> str:
    """计划版本内容指纹（只读派生）：同内容同哈希，跨运行稳定。

    v3.0 为读取时派生（钉住内容不可变，故同版本哈希恒定）；v3.1 AUD-2
    版本 diff 落地时升为钉住时存储（hash 落行）。
    """
    payload = {"title": plan.title, "steps": plan.steps or []}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return f"sha256:{digest.hexdigest()}"


def serialize_plan_version(plan: AgentPlan) -> dict[str, Any]:
    """版本序列化：计划行 + 内容指纹（PLAN-4 AC4 / PLAN-5 AC1）。"""
    data = serialize_plan(plan)
    data["contentHash"] = canonical_content_hash(plan)
    return data


def serialize_plan_run(
    run: Any,
    *,
    plan_revision: int,
    content_hash: str,
    delivery: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """钉住计划运行投影（agent_trigger_runs 行 trigger_type=pinned_plan）。"""
    return {
        "id": run.id,
        "status": run.status,
        "triggerType": run.trigger_type,
        "eventSummary": run.event_summary,
        "conversationId": run.run_ref_id,
        "terminalReason": run.terminal_reason,
        "cost": run.cost or {},
        "startedAt": run.started_at.isoformat() if run.started_at else None,
        "finishedAt": run.finished_at.isoformat() if run.finished_at else None,
        "planRevision": plan_revision,
        "contentHash": content_hash,
        "delivery": delivery,
    }


def _valid_delivery_snapshot(snapshot: Any) -> bool:
    """Reject incomplete or inconsistent JSONB without losing unrelated runs."""
    if not isinstance(snapshot, dict):
        return False
    message_id = snapshot.get("messageId")
    content = snapshot.get("content")
    return bool(
        isinstance(message_id, str)
        and message_id.strip()
        and isinstance(content, str)
        and content.strip()
        and snapshot.get("contentHash") == f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}"
    )


def _visible_delivery_candidate(run: AgentTriggerRun, actor_user_id: str | None) -> bool:
    return bool(
        actor_user_id
        and run.status == "succeeded"
        and run.created_by == actor_user_id
        and run.run_ref_type == "agent_session"
        and run.run_ref_id
        and _valid_delivery_snapshot(run.delivery_snapshot)
    )


async def _existing_delivery_sources(
    session, workspace_id: str, runs, *, for_review: bool = False
) -> set[tuple[str, str]]:
    if not runs:
        return set()
    query = (
        select(ConversationMessage.conversation_id, ConversationMessage.id)
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(
            Conversation.workspace_id == workspace_id,
            Conversation.surface == "workspace_agent",
            ConversationMessage.role == "assistant",
            ConversationMessage.id.in_([run.delivery_snapshot["messageId"] for run in runs]),
        )
    )
    if for_review:
        # A concurrent rewind or workspace change must serialize with the
        # decision. List reads stay non-locking.
        query = query.with_for_update(read=True, of=(Conversation, ConversationMessage))
    rows = await session.execute(query)
    return {(conversation_id, message_id) for conversation_id, message_id in rows}


def _serialize_delivery(
    run: AgentTriggerRun,
    sources: set[tuple[str, str]],
    *,
    can_review: bool,
) -> dict[str, Any] | None:
    snapshot = run.delivery_snapshot
    if not snapshot or (run.run_ref_id, snapshot["messageId"]) not in sources:
        return None
    review = run.delivery_review or {}
    return {
        "state": review.get("state", "pending"),
        "content": snapshot["content"],
        "contentHash": snapshot["contentHash"],
        "canReview": can_review and not review,
        "reason": review.get("reason"),
        "reviewedBy": review.get("reviewedBy"),
        "reviewedAt": review.get("reviewedAt"),
    }


async def review_plan_delivery(
    workspace_id: str,
    plan_id: str,
    run_id: str,
    *,
    actor_user_id: str | None,
    decision: str,
    content_hash: str,
    reason: str | None,
) -> dict[str, Any] | None:
    async with session_factory.create_session() as session:
        run = await session.scalar(
            select(AgentTriggerRun)
            .join(AgentPlan, AgentPlan.id == plan_id)
            .where(
                AgentPlan.workspace_id == workspace_id,
                AgentTriggerRun.workspace_id == workspace_id,
                AgentTriggerRun.id == run_id,
                AgentTriggerRun.trigger_id == f"plan:{plan_id}",
                AgentTriggerRun.trigger_type == "pinned_plan",
            )
            .with_for_update(of=AgentTriggerRun)
        )
        if run is None or not actor_user_id or run.created_by != actor_user_id:
            return None
        if not _visible_delivery_candidate(run, actor_user_id):
            raise DeliveryReviewConflictError("本次运行没有可验收的成果")
        sources = await _existing_delivery_sources(session, workspace_id, [run], for_review=True)
        delivery = _serialize_delivery(run, sources, can_review=True)
        if delivery is None:
            return None
        if delivery["contentHash"] != content_hash:
            raise DeliveryReviewConflictError("成果版本已变化，请刷新后重试")
        if run.delivery_review:
            if delivery["state"] == decision and delivery["reason"] == reason:
                return delivery
            raise DeliveryReviewConflictError("本次成果已有验收决定")
        run.delivery_review = {
            "state": decision,
            "reason": reason,
            "reviewedBy": actor_user_id,
            "reviewedAt": datetime.now(UTC).isoformat(),
        }
        await session.commit()
        return _serialize_delivery(run, sources, can_review=True)


async def list_plan_versions(
    workspace_id: str,
    plan_id: str,
    *,
    offset: int = 0,
    limit: int = 100,
) -> tuple[list[AgentPlan], int] | None:
    """版本线（版本化全保留的 draft 历史 + 当前形态），revision 升序。

    版本谱系 = 同 workspace + 同 conversation（无会话来源的计划只含自身）。
    跨工作区 / 不存在的计划返回 None（API 层 404，对齐 05/FR-4 口径）。
    """
    plan = await get_plan(workspace_id, plan_id)
    if plan is None:
        return None
    async with session_factory.create_session() as session:
        conditions = [AgentPlan.workspace_id == workspace_id]
        if plan.conversation_id:
            conditions.append(AgentPlan.conversation_id == plan.conversation_id)
        else:
            conditions.append(AgentPlan.id == plan.id)
        total = (
            await session.execute(select(func.count()).select_from(AgentPlan).where(*conditions))
        ).scalar_one()
        rows = (
            (
                await session.execute(
                    select(AgentPlan)
                    .where(*conditions)
                    .order_by(AgentPlan.plan_revision.asc())
                    .offset(max(0, offset))
                    .limit(max(1, min(limit, 500)))
                )
            )
            .scalars()
            .all()
        )
        return list(rows), int(total)


async def get_plan_version(workspace_id: str, plan_id: str, revision: int) -> AgentPlan | None:
    """单一版本详情（谱系校验：revision 必须属于该计划的版本线）。"""
    plan = await get_plan(workspace_id, plan_id)
    if plan is None:
        return None
    async with session_factory.create_session() as session:
        conditions = [AgentPlan.workspace_id == workspace_id, AgentPlan.plan_revision == revision]
        if plan.conversation_id:
            conditions.append(AgentPlan.conversation_id == plan.conversation_id)
        else:
            conditions.append(AgentPlan.id == plan.id)
        row = (await session.execute(select(AgentPlan).where(*conditions))).scalars().first()
        if row is not None:
            session.expunge(row)
        return row


async def list_plan_runs(
    workspace_id: str,
    plan_id: str,
    *,
    offset: int = 0,
    limit: int = 50,
    actor_user_id: str | None = None,
    can_read_delivery: bool = False,
    can_review_delivery: bool = False,
) -> tuple[list[dict[str, Any]], int] | None:
    """钉住计划运行列表（PLAN-4 AC4：带 plan_version + content_hash）。

    数据源 = agent_trigger_runs 行（trigger_type=pinned_plan, trigger_id=plan:<id>），
    即 03 持久队列的 run 即队列项投影——不复制运行记录（18/FR-10 v2.0：读路径投影）。
    """
    plan = await get_plan(workspace_id, plan_id)
    if plan is None:
        return None
    revision = plan.plan_revision
    hash_ = canonical_content_hash(plan)
    async with session_factory.create_session() as session:
        conditions = [
            AgentTriggerRun.workspace_id == workspace_id,
            AgentTriggerRun.trigger_id == f"plan:{plan_id}",
            AgentTriggerRun.trigger_type == "pinned_plan",
        ]
        total = (
            await session.execute(select(func.count()).select_from(AgentTriggerRun).where(*conditions))
        ).scalar_one()
        rows = (
            (
                await session.execute(
                    select(AgentTriggerRun)
                    .where(*conditions)
                    .order_by(AgentTriggerRun.created_at.desc())
                    .offset(max(0, offset))
                    .limit(max(1, min(limit, 200)))
                )
            )
            .scalars()
            .all()
        )
        candidates = [
            row for row in rows
            if can_read_delivery and _visible_delivery_candidate(row, actor_user_id)
        ]
        sources = await _existing_delivery_sources(session, workspace_id, candidates)
        deliveries = {
            row.id: _serialize_delivery(row, sources, can_review=can_review_delivery)
            for row in candidates
        }
        items = [
            serialize_plan_run(
                row, plan_revision=revision, content_hash=hash_, delivery=deliveries.get(row.id)
            )
            for row in rows
        ]
        return items, int(total)
