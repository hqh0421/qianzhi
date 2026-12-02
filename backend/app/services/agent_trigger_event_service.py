"""常驻任务站内事件源（模块 17 FR-2c）。

期一事件类型闭集（与既有审计动作名对齐，新增类型须在此显式登记——
不给"任意事件"开口子，邮件/IM 频道留期二）。publish 为后台派发入口：
无匹配 Trigger 时零成本（一次索引查询），匹配则逐个 fire_trigger（fire 内部
自带启用/频率/幂等守卫）；单个 Trigger 失败不影响其余派发。
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select

from app.libs.logging import get_logger

logger = get_logger("service.trigger_event")

# 期一站内事件闭集（PRD FR-2：工单/知识库更新/告警类；对齐既有审计动作）
PLATFORM_EVENT_TYPES = (
    "knowledge_base.created",
    "knowledge_base.updated",
    "knowledge_document.created",
    "workflow_run.completed",
)


def validate_event_type(event_type: str) -> str:
    if event_type not in PLATFORM_EVENT_TYPES:
        raise ValueError(
            "期一站内事件类型必须是：" + "、".join(PLATFORM_EVENT_TYPES) + "（新类型须在模块 17 登记）"
        )
    return event_type


async def publish_platform_event(
    event_type: str,
    workspace_id: str,
    *,
    payload: dict[str, Any] | None = None,
    summary: str = "",
) -> int:
    """把一条平台站内事件派发给工作区内匹配的启用 Trigger，返回触发数。"""
    from app.db.session_factory import session_factory
    from app.models.agent_trigger import TRIGGER_STATUS_ACTIVE, AgentTrigger
    from app.services.agent_trigger_execution_service import fire_trigger

    async with session_factory.create_session() as session:
        triggers = (
            (
                await session.execute(
                    select(AgentTrigger).where(
                        AgentTrigger.workspace_id == workspace_id,
                        AgentTrigger.trigger_type == "event",
                        AgentTrigger.event_type == event_type,
                        AgentTrigger.enabled.is_(True),
                        AgentTrigger.status == TRIGGER_STATUS_ACTIVE,
                    )
                )
            )
            .scalars()
            .all()
        )
        trigger_ids = [t.id for t in triggers]

    fired = 0
    for trigger_id in trigger_ids:
        # FR-5：站内事件同键同窗口去重（键=trigger+事件负载摘要），重复事件不重复执行
        dedup_key = hashlib.sha256(
            f"{trigger_id}:{event_type}:{sorted((payload or {}).items())}".encode("utf-8")
        ).hexdigest()[:64]
        try:
            result = await fire_trigger(
                trigger_id,
                source="event",
                event_type=event_type,
                event_summary=summary or event_type,
                event_payload=payload or {},
                dedup_key=dedup_key,
            )
            if result.get("status") in ("succeeded", "running", "duplicate"):
                fired += 1
        except Exception:
            logger.exception("Event trigger fire failed: trigger=%s event=%s", trigger_id, event_type)
    if trigger_ids and not fired:
        logger.warning("Event %s matched %d triggers but none fired", event_type, len(trigger_ids))
    return fired
