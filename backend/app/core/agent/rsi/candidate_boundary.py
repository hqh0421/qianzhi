"""RSI 候选变体的冻结边界校验器。

产品依据：docs/prd/modules/16-agent-harness-self-improvement.md §7 冻结边界、FR-3/FR-4。
唯一职责：判断一份 `specOverride` 是否允许进入候选绑定；不做组装、不做执行。

设计取舍（2026-11-11）：
- 只做**确定性硬校验**：字段白名单、类型与范围、工具授权、执行策略白名单。
- 不对 `instructions` 做关键词猜测式"权限内容检测"——平台当前没有机器可识别的
  冻结 PromptBlock 标记（`PromptBlock` 只有 id/version/owner/priority/content），
  编造关键词匹配会制造"看起来安全"的假象。指令内容的边界由人工 diff 复核兜底，
  见 `requires_manual_review()`。
- `frozen_markers` 作为显式扩展点保留：将来平台侧引入冻结块标记后再填入，
  不在本期臆造标记语法。
"""

from __future__ import annotations

from dataclasses import dataclass, field

ALLOWED_SPEC_FIELDS = frozenset(
    {"instructions", "toolNames", "maxSteps", "executionStrategy", "modelRolePolicy"}
)
ALLOWED_MODEL_ROLES = frozenset({'main', 'planner', 'executor', 'reviewer'})
ALLOWED_EXECUTION_STRATEGIES = frozenset({"auto", "react", "plan_and_execute"})

MAX_INSTRUCTIONS_CHARS = 20_000
MIN_STEPS = 1
MAX_STEPS = 60
MAX_TOOL_COUNT = 32
FORBIDDEN_TOOL_NAMES = frozenset({"*", ""})


@dataclass(frozen=True)
class BoundaryViolation:
    """一条边界违规。code 稳定可判定，message 面向人。"""

    field: str
    code: str
    message: str


@dataclass
class BoundaryResult:
    ok: bool
    violations: list[BoundaryViolation] = field(default_factory=list)
    sanitized: dict = field(default_factory=dict)

    @property
    def codes(self) -> list[str]:
        return [v.code for v in self.violations]

    def requires_manual_review(self) -> bool:
        """指令或模型配比被改写时必须人工看 diff；这不是失败，是流程要求。

        模型配比变更（14/ME-2）属执行策略级变更——直接决定"哪个模型花哪类
        token"，与改指令同级，强制人工复核。
        """
        return "instructions" in self.sanitized or "modelRolePolicy" in self.sanitized


def _violate(result: BoundaryResult, field_name: str, code: str, message: str) -> None:
    result.violations.append(BoundaryViolation(field=field_name, code=code, message=message))


def validate_candidate_spec(
    spec: object,
    *,
    allowed_tools: set[str] | frozenset[str] | None = None,
    frozen_markers: tuple[str, ...] = (),
) -> BoundaryResult:
    """校验候选 specOverride。

    allowed_tools 为 None 表示本层不做工具目录授权校验（由调用方在授权上下文已知时传入）。
    传空集合表示"该 Agent 当前没有任何可用工具"，任何工具引用都会被拒。
    """

    result = BoundaryResult(ok=False)

    if not isinstance(spec, dict):
        _violate(result, "", "not_object", "specOverride 必须是对象")
        return result

    if not spec:
        _violate(result, "", "empty_spec", "specOverride 不能为空，至少声明一项改动")
        return result

    extra = sorted(set(spec) - ALLOWED_SPEC_FIELDS)
    for key in extra:
        _violate(
            result,
            key,
            "field_not_allowed",
            f"字段 {key} 不在可优化范围内"
            "（仅允许 instructions/toolNames/maxSteps/executionStrategy）",
        )

    sanitized: dict = {}

    if "instructions" in spec:
        value = spec["instructions"]
        if not isinstance(value, str):
            _violate(result, "instructions", "type_invalid", "instructions 必须是字符串")
        elif not value.strip():
            _violate(result, "instructions", "empty_value", "instructions 不能为空白")
        elif len(value) > MAX_INSTRUCTIONS_CHARS:
            _violate(
                result,
                "instructions",
                "too_long",
                f"instructions 长度 {len(value)} 超过上限 {MAX_INSTRUCTIONS_CHARS}",
            )
        else:
            hit = next((m for m in frozen_markers if m and m in value), None)
            if hit is not None:
                _violate(result, "instructions", "frozen_marker", f"instructions 含平台冻结标记：{hit}")
            else:
                sanitized["instructions"] = value

    if "toolNames" in spec:
        value = spec["toolNames"]
        if not isinstance(value, list):
            _violate(result, "toolNames", "type_invalid", "toolNames 必须是字符串数组")
        elif len(value) > MAX_TOOL_COUNT:
            _violate(result, "toolNames", "too_many", f"toolNames 数量 {len(value)} 超过上限 {MAX_TOOL_COUNT}")
        else:
            names: list[str] = []
            unnamed = False
            for item in value:
                if not isinstance(item, str):
                    unnamed = True
                    break
                name = item.strip()
                if name in FORBIDDEN_TOOL_NAMES:
                    _violate(result, "toolNames", "forbidden_tool_name", "toolNames 不允许空名或通配符 *")
                    continue
                if name in names:
                    continue
                names.append(name)
            if unnamed:
                _violate(result, "toolNames", "type_invalid", "toolNames 必须全部是字符串")
            elif names:
                if allowed_tools is not None:
                    unauthorized = [n for n in names if n not in allowed_tools]
                    if unauthorized:
                        _violate(
                            result,
                            "toolNames",
                            "tool_not_authorized",
                            "候选引用了未配置或未授权的工具：" + ", ".join(sorted(unauthorized)),
                        )
                sanitized["toolNames"] = names

    if "maxSteps" in spec:
        value = spec["maxSteps"]
        if isinstance(value, bool) or not isinstance(value, int):
            _violate(result, "maxSteps", "type_invalid", "maxSteps 必须是整数")
        elif value < MIN_STEPS or value > MAX_STEPS:
            _violate(result, "maxSteps", "out_of_range", f"maxSteps 必须在 {MIN_STEPS}~{MAX_STEPS} 之间，当前 {value}")
        else:
            sanitized["maxSteps"] = value

    if "executionStrategy" in spec:
        value = spec["executionStrategy"]
        if not isinstance(value, str):
            _violate(result, "executionStrategy", "type_invalid", "executionStrategy 必须是字符串")
        elif value not in ALLOWED_EXECUTION_STRATEGIES:
            _violate(
                result,
                "executionStrategy",
                "unsupported_strategy",
                "executionStrategy 仅支持 " + "/".join(sorted(ALLOWED_EXECUTION_STRATEGIES)),
            )
        else:
            sanitized["executionStrategy"] = value

    if "modelRolePolicy" in spec:
        # 14/ME-2 模型配比候选：role → model_id 映射。结构校验在此（纯函数）；
        # 模型存在性/enabled 校验由有 session 的服务层复核（提案/采纳两处）。
        value = spec["modelRolePolicy"]
        if not isinstance(value, dict) or not value:
            _violate(result, "modelRolePolicy", "type_invalid",
                     "modelRolePolicy 必须是非空对象（role → modelId）")
        else:
            bad_roles = sorted(set(value) - ALLOWED_MODEL_ROLES)
            if bad_roles:
                _violate(result, "modelRolePolicy", "role_not_allowed",
                         f"模型角色越界：{bad_roles}（仅允许 main/planner/executor/reviewer）")
            for role, model_id in sorted(value.items()):
                if role in ALLOWED_MODEL_ROLES and (
                    not isinstance(model_id, str) or not model_id.strip()
                ):
                    _violate(result, "modelRolePolicy", "model_id_invalid",
                             f"{role} 的 modelId 必须是非空字符串")
            if not result.violations:
                sanitized["modelRolePolicy"] = dict(value)

    result.ok = not result.violations
    # fail-closed：任一项违规就整体拒绝，不返回"部分可用"的 spec，
    # 避免调用方误用半份配置（例如漏掉被拒的 toolNames 后按更宽的工具集执行）。
    result.sanitized = sanitized if result.ok else {}
    return result


__all__ = [
    "ALLOWED_EXECUTION_STRATEGIES",
    "ALLOWED_SPEC_FIELDS",
    "BoundaryResult",
    "BoundaryViolation",
    "validate_candidate_spec",
]
