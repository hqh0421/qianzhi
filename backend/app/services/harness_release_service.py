"""发布版本的采纳与回滚（FR-13/FR-14）。

采纳是本模块唯一能"改动线上 Agent 行为"的入口，因此三条纪律必须落实在代码里：

1. **先查门禁再发布**，不信任调用方传入的"已通过"标记，一律回表读
   `harness_experiment_verdicts.gate_eligible` 与 `judge_outcome`。
2. **发布记录不可变**：只会新增行和改 status，`spec_override` 写入后不再更新。
3. **active 唯一由数据库索引兜底**：先把旧 active 降级再插新 active，两步同一事务，
   并发冲突时数据库直接拒绝，不会出现两个 active。

回滚不产生新 revision，只切换指针——否则版本号会因回滚而膨胀，历史失去可比性。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.rsi.release import (
    RELEASE_ACTIVE,
    RELEASE_ROLLED_BACK,
    RELEASE_SUPERSEDED,
    ReleaseRejectedError,
    assert_can_adopt,
    assert_release_transition,
    next_revision,
    normalize_spec,
    pick_rollback_target,
)
from app.libs.logging import get_logger
from app.models.harness_experiment import HarnessExperiment
from app.models.harness_judgement import HarnessExperimentVerdict
from app.models.harness_release import HarnessRelease
from app.services import identity_service
from app.services.harness_id_utils import new_id as _new_id

logger = get_logger("services.harness_release")

AUDIT_RESOURCE_TYPE = "harness_release"
SUBAGENT_AUDIT_RESOURCE = "harness_subagent"


class ReleaseNotFoundError(LookupError):
    """目标发布版本或候选不存在。"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _apply_model_role_policy(
    session: AsyncSession, *, workspace_id: str, policy: dict[str, str]
) -> list[str]:
    """把 modelRolePolicy 同步进 workspace.agent_model_policy（14/ME-2 生效链）。

    role → ``{role}ModelId`` 字段；空 modelId 视为清除该项（恢复继承默认）。
    返回实际写入的 role 清单。
    """
    if not policy:
        return []
    from app.models.identity import Workspace

    workspace = await session.get(Workspace, workspace_id)
    if workspace is None:
        return []
    applied = _apply_policy_to_workspace(workspace, policy)
    await session.flush()
    return applied


def _apply_policy_to_workspace(workspace: Any, policy: dict[str, str]) -> list[str]:
    """对 workspace 对象执行配比写入（纯对象操作，测试可直接注入假 workspace）。"""
    policy_map = dict(workspace.agent_model_policy or {})
    applied: list[str] = []
    for role, model_id in policy.items():
        key = f"{role}ModelId"
        policy_map[key] = model_id
        applied.append(role)
    workspace.agent_model_policy = policy_map
    return applied


async def _revoke_model_role_policy(
    session: AsyncSession, *, workspace_id: str, roles: list[str]
) -> list[str]:
    """回滚语义：把被回滚 release 的配比角色恢复为继承默认（清除 ModelId 项）。"""
    if not roles:
        return []
    from app.models.identity import Workspace

    workspace = await session.get(Workspace, workspace_id)
    if workspace is None:
        return []
    revoked = _revoke_policy_on_workspace(workspace, roles)
    await session.flush()
    return revoked


def _revoke_policy_on_workspace(workspace: Any, roles: list[str]) -> list[str]:
    """对 workspace 对象清除配比角色（恢复继承默认）。"""
    policy_map = dict(workspace.agent_model_policy or {})
    revoked: list[str] = []
    for role in roles:
        key = f"{role}ModelId"
        if policy_map.get(key):
            policy_map.pop(key, None)
            revoked.append(role)
    workspace.agent_model_policy = policy_map
    return revoked


async def adopt_candidate(
    session: AsyncSession,
    *,
    workspace_id: str,
    experiment_id: str,
    candidate_id: str,
    note: str = "",
    actor_id: str | None = None,
) -> HarnessRelease:
    """把已过门禁的候选采纳为新发布版本（FR-13）。"""
    experiment = (
        await session.execute(
            select(HarnessExperiment).where(
                HarnessExperiment.id == experiment_id,
                HarnessExperiment.workspace_id == workspace_id,
            )
        )
    ).scalars().first()
    if experiment is None:
        raise ReleaseNotFoundError("实验不存在")

    verdict = (
        await session.execute(
            select(HarnessExperimentVerdict).where(
                HarnessExperimentVerdict.experiment_id == experiment_id,
                HarnessExperimentVerdict.candidate_id == candidate_id,
            )
        )
    ).scalars().first()
    if verdict is None:
        raise ReleaseNotFoundError("该候选还没有判定结论，不能采纳")

    assert_can_adopt(
        gate_eligible=bool(verdict.gate_eligible),
        judge_outcome=verdict.judge_outcome,
        blockers=list(verdict.blockers or ()),
    )

    raw_spec = _candidate_spec(experiment, candidate_id)
    allowed_tools = _allowed_tools(experiment.subagent_id)
    normalized = normalize_spec(raw_spec, allowed_tools=allowed_tools)

    existing = await _revisions(session, workspace_id, experiment.subagent_id)
    revision = next_revision(existing)

    # 旧 active 先降级；同一事务内完成，避免"两个 active"撞唯一索引
    current = (
        await session.execute(
            select(HarnessRelease).where(
                HarnessRelease.workspace_id == workspace_id,
                HarnessRelease.subagent_id == experiment.subagent_id,
                HarnessRelease.status == RELEASE_ACTIVE,
            )
        )
    ).scalars().first()
    previous_id = ""
    if current is not None:
        assert_release_transition(current.status, RELEASE_SUPERSEDED)
        current.status = RELEASE_SUPERSEDED
        previous_id = current.id

    release = HarnessRelease(
        id=_new_id(),
        workspace_id=workspace_id,
        subagent_id=experiment.subagent_id,
        revision=revision,
        source_experiment_id=experiment.id,
        source_candidate_id=candidate_id,
        spec_override=normalized.as_dict(),
        status=RELEASE_ACTIVE,
        note=(note or "")[:500],
        adopted_by=actor_id,
        adopted_at=_now(),
    )
    session.add(release)
    await session.flush()

    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_rsi.adopt",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=release.id,
        metadata={
            "subagentId": experiment.subagent_id,
            "revision": revision,
            "experimentId": experiment.id,
            "candidateId": candidate_id,
            "previousReleaseId": previous_id,
            "fields": sorted(normalized.as_dict()),
            "judgeOutcome": verdict.judge_outcome,
        },
    )
    # 14/ME-2 生效链：模型配比（role→modelId）同步到 workspace.agent_model_policy
    # ——ME-1 的 resolve_role_model 读这里，采纳即刻对新 run 生效（数据驱动热更）。
    policy_applied = await _apply_model_role_policy(
        session, workspace_id=workspace_id, policy=normalized.model_role_policy
    )
    await session.commit()
    logger.info(
        "harness_rsi.release_adopted subagent=%s revision=%d experiment=%s candidate=%s "
        "model_policy_applied=%s",
        experiment.subagent_id,
        revision,
        experiment.id,
        candidate_id,
        policy_applied,
    )
    return release


async def rollback(
    session: AsyncSession,
    *,
    workspace_id: str,
    subagent_id: str,
    target_release_id: str | None = None,
    reason: str = "",
    actor_id: str | None = None,
) -> HarnessRelease:
    """把 active 指针切回上一个版本（FR-13 的一键回滚）。

    `target_release_id` 为空时取当前版本之前最近的一条，避免连续回滚在最新两版
    之间反复横跳。
    """
    releases = list(
        (
            await session.execute(
                select(HarnessRelease)
                .where(
                    HarnessRelease.workspace_id == workspace_id,
                    HarnessRelease.subagent_id == subagent_id,
                )
                .order_by(HarnessRelease.revision.desc())
            )
        ).scalars().all()
    )
    if not releases:
        raise ReleaseNotFoundError("该子代理没有任何发布版本，无从回滚")

    current = next((item for item in releases if item.status == RELEASE_ACTIVE), None)
    if current is None:
        raise ReleaseRejectedError("当前没有 active 版本，无法回滚")

    if target_release_id:
        target = next((item for item in releases if item.id == target_release_id), None)
        if target is None:
            raise ReleaseNotFoundError("目标发布版本不存在")
        if target.id == current.id:
            raise ReleaseRejectedError("目标版本已是当前版本，无需回滚")
    else:
        target = pick_rollback_target(releases, current)
        if target is None:
            raise ReleaseRejectedError("没有可回滚的历史版本")

    assert_release_transition(current.status, RELEASE_ROLLED_BACK)
    assert_release_transition(target.status, RELEASE_ACTIVE)

    moment = _now()
    current.status = RELEASE_ROLLED_BACK
    current.rolled_back_at = moment
    current.rollback_reason = (reason or "")[:500]
    target.status = RELEASE_ACTIVE
    target.rolled_back_at = None
    # 14/ME-2 回滚生效链：撤销被回滚版本的模型配比（恢复继承默认），应用回滚
    # 目标自带的配比（若有）——与指针切换同一事务，保证可回退性。
    from app.models.identity import Workspace

    workspace_row = await session.get(Workspace, workspace_id)
    if workspace_row is not None:
        _revoke_policy_on_workspace(
            workspace_row,
            list((getattr(current, "spec_override", None) or {}).get("modelRolePolicy") or {}),
        )
        _apply_policy_to_workspace(
            workspace_row,
            (getattr(target, "spec_override", None) or {}).get("modelRolePolicy") or {},
        )
    await session.flush()

    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_rsi.rollback",
        resource_type=SUBAGENT_AUDIT_RESOURCE,
        resource_id=subagent_id,
        metadata={
            "fromReleaseId": current.id,
            "fromRevision": current.revision,
            "toReleaseId": target.id,
            "toRevision": target.revision,
            "reason": reason,
        },
    )
    await session.commit()
    logger.info(
        "harness_rsi.release_rolled_back subagent=%s from=%d to=%d",
        subagent_id,
        current.revision,
        target.revision,
    )
    return target


async def list_releases(
    session: AsyncSession, *, workspace_id: str, subagent_id: str | None = None
) -> list[HarnessRelease]:
    stmt = select(HarnessRelease).where(HarnessRelease.workspace_id == workspace_id)
    if subagent_id:
        stmt = stmt.where(HarnessRelease.subagent_id == subagent_id)
    stmt = stmt.order_by(HarnessRelease.subagent_id, HarnessRelease.revision.desc())
    return list((await session.execute(stmt)).scalars().all())


async def active_specs(session: AsyncSession, *, workspace_id: str) -> dict[str, dict]:
    """运行时读取：subagent_id → 当前生效的 spec。没有发布记录的子代理不出现。"""
    rows = (
        await session.execute(
            select(HarnessRelease).where(
                HarnessRelease.workspace_id == workspace_id,
                HarnessRelease.status == RELEASE_ACTIVE,
            )
        )
    ).scalars().all()
    return {
        row.subagent_id: dict(row.spec_override or {})
        for row in rows
        if isinstance(row.spec_override, dict) and row.spec_override
    }


async def _revisions(session: AsyncSession, workspace_id: str, subagent_id: str) -> Sequence[int]:
    rows = (
        await session.execute(
            select(HarnessRelease.revision).where(
                HarnessRelease.workspace_id == workspace_id,
                HarnessRelease.subagent_id == subagent_id,
            )
        )
    ).scalars().all()
    return list(rows)


def _candidate_spec(experiment: HarnessExperiment, candidate_id: str) -> dict[str, Any]:
    for item in experiment.candidates or []:
        if str(item.get("candidateId") or item.get("candidate_id") or "") == candidate_id:
            spec = item.get("specOverride") or item.get("spec_override") or {}
            return spec if isinstance(spec, dict) else {}
    raise ReleaseNotFoundError(f"实验里没有候选 {candidate_id}")


def _allowed_tools(subagent_id: str) -> tuple[str, ...]:
    """取子代理当前授权工具集。取不到就拒绝发布，不猜。"""
    from app.core.agent.agents import create_default_subagent_registry

    definition = create_default_subagent_registry().get(subagent_id)
    if definition is None:
        raise ReleaseNotFoundError(f"子代理不存在：{subagent_id}")
    return tuple(definition.tools)


__all__ = [
    "ReleaseNotFoundError",
    "active_specs",
    "adopt_candidate",
    "list_releases",
    "rollback",
]
