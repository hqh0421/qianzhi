"""RSI 候选会话绑定服务：创建、失效、查表。

三条硬约束（对应 PRD 模块 16 §7、FR-3、FR-7、FR-21）：

1. **创建即校验**：候选 spec 复用冻结边界校验器，越权/越界直接拒绝，不留"部分可用"的配置。
2. **查表不校验**：委派路径只做一次主键查询，不重复校验、不重试，保证主链延迟不变。
3. **查表 fail-open**：表缺失、数据库异常、绑定过期一律视为"未命中"，回落基线配置；
   异常本身要告警，但不能把主链聊天拖下水。
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.rsi.candidate_boundary import BoundaryResult, validate_candidate_spec
from app.libs.logging import get_logger
from app.models.harness_candidate_binding import (
    BINDING_STATUS_ACTIVE,
    BINDING_STATUS_INVALIDATED,
    HarnessCandidateBinding,
)
from app.services import identity_service

logger = get_logger("service.harness_candidate_binding")

AUDIT_RESOURCE_TYPE = "harness_candidate_binding"


class CandidateBindingError(Exception):
    """绑定相关业务错误基类；API 层据 status_code 映射 HTTP 状态。"""

    status_code = 400


class CandidateSpecRejectedError(CandidateBindingError):
    status_code = 422

    def __init__(self, boundary: BoundaryResult) -> None:
        self.boundary = boundary
        detail = "；".join(f"{item.field or 'spec'}:{item.message}" for item in boundary.violations)
        super().__init__(f"候选配置被冻结边界拒绝：{detail}")
        self.violations = [
            {"field": item.field, "code": item.code, "message": item.message} for item in boundary.violations
        ]


class CandidateBindingConflictError(CandidateBindingError):
    status_code = 409


def spec_fingerprint(spec: dict) -> str:
    """稳定的内容指纹：同 candidateId 换内容时能直接看出被替换过。"""
    canonical = json.dumps(spec, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def binding_is_live(binding: HarnessCandidateBinding, now: datetime | None = None) -> bool:
    """有效 = 状态 active 且未过期。过期不写状态，靠时间判定，避免额外写放大。"""
    if binding.status != BINDING_STATUS_ACTIVE:
        return False
    expires_at = binding.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > (now or datetime.now(timezone.utc))


async def _load_existing(
    session: AsyncSession,
    workspace_id: str,
    conversation_ids: list[str],
) -> dict[str, HarnessCandidateBinding]:
    if not conversation_ids:
        return {}
    stmt = select(HarnessCandidateBinding).where(
        HarnessCandidateBinding.workspace_id == workspace_id,
        HarnessCandidateBinding.conversation_id.in_(conversation_ids),
    )
    rows = (await session.execute(stmt)).scalars().all()
    return {row.conversation_id: row for row in rows}


async def create_bindings(
    session: AsyncSession,
    *,
    workspace_id: str,
    candidate_id: str,
    experiment_id: str,
    subagent_id: str,
    spec_override: dict,
    conversation_ids: list[str],
    expires_at: datetime,
    actor_id: str | None,
    allowed_tools: set[str] | frozenset[str] | None = None,
) -> list[HarnessCandidateBinding]:
    """批量创建绑定。

    同一会话已有**有效**绑定 → 409（不允许一话两配）；
    已有**失效或过期**行 → 原地复用，不新增行（避免重跑实验时表无限增长）。
    """

    boundary = validate_candidate_spec(spec_override, allowed_tools=allowed_tools)
    if not boundary.ok:
        raise CandidateSpecRejectedError(boundary)

    sanitized = boundary.sanitized
    fingerprint = spec_fingerprint(sanitized)
    now = datetime.now(timezone.utc)

    existing = await _load_existing(session, workspace_id, conversation_ids)
    conflicts = [cid for cid, row in existing.items() if binding_is_live(row, now)]
    if conflicts:
        raise CandidateBindingConflictError(
            "以下会话已有生效中的候选绑定：" + "、".join(sorted(conflicts)[:10])
        )

    rows: list[HarnessCandidateBinding] = []
    for conversation_id in conversation_ids:
        row = existing.get(conversation_id)
        if row is None:
            row = HarnessCandidateBinding(
                id=str(uuid.uuid4()),
                workspace_id=workspace_id,
                conversation_id=conversation_id,
                created_by=actor_id,
            )
            session.add(row)
        row.candidate_id = candidate_id
        row.experiment_id = experiment_id
        row.subagent_id = subagent_id
        row.spec_override = sanitized
        row.spec_fingerprint = fingerprint
        row.status = BINDING_STATUS_ACTIVE
        row.expires_at = expires_at
        row.invalidated_at = None
        row.invalidated_reason = ""
        rows.append(row)

    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_candidate_binding.create",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=candidate_id,
        metadata={
            "experimentId": experiment_id,
            "subagentId": subagent_id,
            "conversationIds": conversation_ids[:50],
            "conversationCount": len(conversation_ids),
            "specFingerprint": fingerprint,
            "fields": sorted(sanitized),
            "requiresManualReview": boundary.requires_manual_review(),
        },
    )
    await session.commit()
    return rows


async def invalidate_bindings(
    session: AsyncSession,
    *,
    workspace_id: str,
    reason: str,
    actor_id: str | None,
    candidate_id: str | None = None,
    experiment_id: str | None = None,
    binding_ids: list[str] | None = None,
) -> int:
    """按候选/实验/单条批量失效，返回实际失效条数。实验进入终态时由编排器调用。"""

    stmt = select(HarnessCandidateBinding).where(
        HarnessCandidateBinding.workspace_id == workspace_id,
        HarnessCandidateBinding.status == BINDING_STATUS_ACTIVE,
    )
    if binding_ids:
        stmt = stmt.where(HarnessCandidateBinding.id.in_(binding_ids))
    if candidate_id:
        stmt = stmt.where(HarnessCandidateBinding.candidate_id == candidate_id)
    if experiment_id:
        stmt = stmt.where(HarnessCandidateBinding.experiment_id == experiment_id)

    rows = (await session.execute(stmt)).scalars().all()
    if not rows:
        return 0

    now = datetime.now(timezone.utc)
    for row in rows:
        row.status = BINDING_STATUS_INVALIDATED
        row.invalidated_at = now
        row.invalidated_reason = reason[:200]

    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_candidate_binding.invalidate",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=candidate_id or experiment_id,
        metadata={
            "reason": reason,
            "count": len(rows),
            "conversationIds": [row.conversation_id for row in rows][:50],
        },
    )
    await session.commit()
    return len(rows)


async def resolve_candidate_spec(
    session: AsyncSession,
    *,
    workspace_id: str,
    conversation_id: str,
) -> dict | None:
    """委派前的单次查表入口。任何异常都返回 None（fail-open），只记告警。

    调用方拿到 None 就按已发布 spec 执行，不需要额外分支——"没有候选"本来就是常态。
    """

    if not conversation_id:
        return None
    try:
        stmt = select(HarnessCandidateBinding).where(
            HarnessCandidateBinding.workspace_id == workspace_id,
            HarnessCandidateBinding.conversation_id == conversation_id,
        )
        row = (await session.execute(stmt)).scalars().first()
    except Exception as exc:  # noqa: BLE001 - fail-open 是契约，不是兜底
        logger.warning(
            "harness candidate binding lookup failed (fail-open): workspace=%s conversation=%s error=%s",
            workspace_id,
            conversation_id,
            exc,
        )
        return None

    if row is None or not binding_is_live(row):
        return None
    return dict(row.spec_override or {})
