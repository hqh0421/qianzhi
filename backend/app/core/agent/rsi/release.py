"""Harness 发布版本的确定性约束（FR-13/FR-14）。

采纳 = 把某个候选的 spec 变成一条**不可变的发布记录**，并让运行时读到它。
这里只定义"能不能发布"和"发布什么"，不碰数据库、不碰运行时。

四条硬约束：

1. **只有门禁放行的候选能被采纳**。`worse` 与 `insufficient` 一律拒绝——
   前者会退化，后者说不清。这是 FR-14"禁止自动覆盖生产配置"的第一道门：
   采纳是人工动作，且必须先过确定性门禁。
2. **spec 走白名单收口**。只接受 `instructions/toolNames/maxSteps/executionStrategy`
   四个字段，其余丢弃。多一个字段就意味着多一条绕过冻结边界的路径。
3. **工具只能收窄不能扩张**。候选多报的工具被丢掉而不是报错（提案阶段已校验，
   这里是第二道防线）。
4. **revision 单调递增、active 唯一**。回滚是切换指针（把目标版本设回 active、
   当前版本标 rolled_back），不产生新 revision——否则"第 7 版为什么等于第 3 版"
   永远解释不清。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

RELEASE_ACTIVE = "active"
RELEASE_SUPERSEDED = "superseded"
RELEASE_ROLLED_BACK = "rolled_back"

RELEASE_TRANSITIONS: dict[str, frozenset[str]] = {
    # 被新版本顶掉、或被回滚让位，都可以再被激活——回滚的语义就是把旧版本重新生效。
    # "不可变"约束的是 spec 内容，不是状态。
    RELEASE_ACTIVE: frozenset({RELEASE_SUPERSEDED, RELEASE_ROLLED_BACK}),
    RELEASE_SUPERSEDED: frozenset({RELEASE_ACTIVE}),
    RELEASE_ROLLED_BACK: frozenset({RELEASE_ACTIVE}),
}

# 采纳允许的 judge 结论：更优当然可以；持平也允许（人工判断"不为改进而为稳定"）。
ADOPTABLE_OUTCOMES = frozenset({"better", "same"})

ALLOWED_SPEC_FIELDS = frozenset({"instructions", "toolNames", "maxSteps", "executionStrategy"})
ALLOWED_MODEL_ROLES = frozenset({'main', 'planner', 'executor', 'reviewer'})
ALLOWED_STRATEGIES = frozenset({"auto", "react", "plan_and_execute"})
MAX_INSTRUCTIONS_CHARS = 60_000
MAX_STEPS_UPPER_BOUND = 20


class ReleaseRejectedError(ValueError):
    """采纳或回滚不满足约束（门禁未放行、状态非法、spec 为空）。"""


@dataclass(frozen=True)
class ReleaseSpec:
    """收口后的可发布 spec。字段与 `apply_spec_override` 的入参一致。

    ``model_role_policy``（14/ME-2）：role → modelId 映射；采纳时同步到
    workspace.agent_model_policy（模型经济学生效链），回滚时按 §roll­back 语义恢复。
    """

    instructions: str = ""
    tool_names: tuple[str, ...] = ()
    max_steps: int = 0
    execution_strategy: str = ""
    model_role_policy: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if self.instructions:
            payload["instructions"] = self.instructions
        if self.tool_names:
            payload["toolNames"] = list(self.tool_names)
        if self.max_steps:
            payload["maxSteps"] = self.max_steps
        if self.execution_strategy:
            payload["executionStrategy"] = self.execution_strategy
        if self.model_role_policy:
            payload["modelRolePolicy"] = dict(self.model_role_policy)
        return payload

    @property
    def empty(self) -> bool:
        return not self.as_dict()


def assert_can_adopt(
    *,
    gate_eligible: bool,
    judge_outcome: str,
    blockers: Sequence[str] = (),
) -> None:
    """采纳前的前置校验。任何一条不满足都抛错，不做"部分采纳"。"""
    if not gate_eligible:
        detail = f"（blockers: {', '.join(blockers)}）" if blockers else ""
        raise ReleaseRejectedError(f"候选未通过回归门禁，不能采纳{detail}")
    if judge_outcome not in ADOPTABLE_OUTCOMES:
        raise ReleaseRejectedError(
            f"盲评结论为 {judge_outcome}，只有 {'/'.join(sorted(ADOPTABLE_OUTCOMES))} 可采纳"
        )


def normalize_spec(spec: Any, *, allowed_tools: Sequence[str]) -> ReleaseSpec:
    """白名单收口。未知字段丢弃而非报错：候选可能来自旧版本提案器。"""
    if not isinstance(spec, dict):
        raise ReleaseRejectedError("候选 spec 必须是字典")

    instructions = spec.get("instructions")
    instructions = instructions.strip() if isinstance(instructions, str) else ""
    if len(instructions) > MAX_INSTRUCTIONS_CHARS:
        raise ReleaseRejectedError(f"instructions 超过 {MAX_INSTRUCTIONS_CHARS} 字符上限")

    allowed = set(allowed_tools)
    tool_names: tuple[str, ...] = ()
    raw_tools = spec.get("toolNames")
    if isinstance(raw_tools, list):
        # 只保留原有集合内的工具：多报的丢掉，不能借采纳扩张权限
        deduped: list[str] = []
        for name in raw_tools:
            if isinstance(name, str) and name in allowed and name not in deduped:
                deduped.append(name)
        tool_names = tuple(deduped)
        if not tool_names:
            raise ReleaseRejectedError("toolNames 无一是原授权工具，收窄后为空，拒绝发布")

    max_steps = 0
    raw_steps = spec.get("maxSteps")
    if isinstance(raw_steps, int) and not isinstance(raw_steps, bool):
        if not 1 <= raw_steps <= MAX_STEPS_UPPER_BOUND:
            raise ReleaseRejectedError(f"maxSteps 越界：{raw_steps}")
        max_steps = raw_steps

    strategy = spec.get("executionStrategy")
    execution_strategy = strategy if strategy in ALLOWED_STRATEGIES else ""

    # 14/ME-2：模型配比收口（role 白名单已在 candidate_boundary 校验，此处
    # 防御性再收——旧提案器可能带越界 role，丢弃而非拒绝）。
    model_role_policy: dict[str, str] = {}
    raw_policy = spec.get("modelRolePolicy")
    if isinstance(raw_policy, dict):
        for role, model_id in raw_policy.items():
            if role in ALLOWED_MODEL_ROLES and isinstance(model_id, str) and model_id.strip():
                model_role_policy[str(role)] = model_id.strip()

    normalized = ReleaseSpec(
        instructions=instructions,
        tool_names=tool_names,
        max_steps=max_steps,
        execution_strategy=execution_strategy,
        model_role_policy=model_role_policy,
    )
    if normalized.empty:
        raise ReleaseRejectedError("收口后 spec 为空，没有可发布的变更")
    return normalized


def next_revision(existing: Sequence[int]) -> int:
    return max(existing) + 1 if existing else 1


def assert_release_transition(current: str, target: str) -> None:
    if target not in RELEASE_TRANSITIONS.get(current, frozenset()):
        raise ReleaseRejectedError(f"发布版本状态不允许 {current} → {target}")


def pick_rollback_target(
    releases: Sequence[Any], current: Any
) -> Any | None:
    """回滚目标：当前版本之前最近的一个曾发布过的版本（superseded 或 rolled_back）。

    不选 `revision` 最大的那条非 active 记录，而是按 revision 降序取小于当前版本
    的第一条——否则连续回滚会在两个最新版本之间来回跳。
    """
    candidates = [
        item
        for item in releases
        if item.id != current.id
        and item.revision < current.revision
        and item.status in {RELEASE_SUPERSEDED, RELEASE_ROLLED_BACK}
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda item: item.revision)


__all__ = [
    "ADOPTABLE_OUTCOMES",
    "ALLOWED_SPEC_FIELDS",
    "ALLOWED_STRATEGIES",
    "MAX_INSTRUCTIONS_CHARS",
    "MAX_STEPS_UPPER_BOUND",
    "RELEASE_ACTIVE",
    "RELEASE_ROLLED_BACK",
    "RELEASE_SUPERSEDED",
    "RELEASE_TRANSITIONS",
    "ReleaseRejectedError",
    "ReleaseSpec",
    "assert_can_adopt",
    "assert_release_transition",
    "next_revision",
    "normalize_spec",
    "pick_rollback_target",
]
