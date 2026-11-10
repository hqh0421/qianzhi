"""RSI 变体提案的确定性归约层（FR-2/FR-3/FR-4）。

职责边界：纯函数，不访问数据库、不调用模型、不写日志。
输入是提案器（LLM）的原始输出 + 基线 spec + 基线轨迹观测 + 约束，
输出是可直接进入实验执行的候选，以及**逐条拒绝记录**。

三个刻意的取舍：

1. 拒绝必须留记录，不能静默过滤。模型越界的提案本身就是"改坏 harness 未遂"的证据，
   运营需要看到它想改什么、因为哪条规则被拒；静默丢弃会让优化面板永远显示一切正常。
2. 归因必须有轨迹证据。要求 `attribution.evidenceCaseIds` 落在本轮观测到的 case 内，
   且存在失败样本时必须至少引用一条失败 case。没有证据的归因就是自由发挥。
3. 候选 ID 由内容派生（experiment + subagent + 规范化 spec 的哈希）。同一份改动重复提案
   得到同一个 ID，绑定与实验对账天然幂等，也让"第几轮改了什么"可追溯。
"""

from __future__ import annotations

import difflib
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from app.core.agent.rsi.candidate_boundary import validate_candidate_spec

PROPOSAL_VERSION = "1"
MAX_CANDIDATES_HARD_LIMIT = 6
MAX_DIFF_LINES = 300
MAX_TITLE_CHARS = 120

# 拒绝原因码：稳定可判定，前端按码分组，文案可变。
REJECT_MALFORMED = "malformed_candidate"
REJECT_NO_CHANGE = "no_change"
REJECT_DUPLICATE = "duplicate_candidate"
REJECT_BOUNDARY = "boundary_violation"
REJECT_RATIONALE_MISSING = "rationale_missing"
REJECT_IMPACT_MISSING = "expected_impact_missing"
REJECT_UNKNOWN_CASE = "unknown_case"
REJECT_UNKNOWN_RUBRIC = "unknown_rubric"
REJECT_ATTRIBUTION_MISSING = "attribution_missing"
REJECT_ATTRIBUTION_NOT_GROUNDED = "attribution_not_grounded"
REJECT_BUDGET = "budget_exceeded"

ALLOWED_DIRECTIONS = frozenset({"improve", "hold", "mixed"})
PASS_OUTCOME = "pass"


class ProposalFormatError(ValueError):
    """提案器输出整体不可用（不是某一条候选不合格）。"""


@dataclass(frozen=True)
class TraceObservation:
    """一条基线轨迹的摘要。只保留归因与影响面判断需要的字段。"""

    case_id: str
    outcome: str = "fail"
    reason_codes: tuple[str, ...] = ()
    findings: tuple[str, ...] = ()

    @property
    def failed(self) -> bool:
        return self.outcome != PASS_OUTCOME


@dataclass(frozen=True)
class FieldDelta:
    """单字段改动。instructions 不整段回传（基线正文可由 agentId 重新取），只给 unified diff。"""

    field: str
    before: Any = None
    after: Any = None
    before_chars: int = 0
    after_chars: int = 0
    unified_diff: str = ""


@dataclass(frozen=True)
class ProposedCandidate:
    candidate_id: str
    title: str
    spec_override: dict
    changed_fields: tuple[str, ...]
    diff: tuple[FieldDelta, ...]
    rationale: tuple[dict, ...]
    attribution: dict
    expected_impact: dict
    fingerprint: str
    requires_manual_review: bool


@dataclass(frozen=True)
class ProposalRejection:
    title: str
    codes: tuple[str, ...]
    message: str
    spec_override: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ProposalOutcome:
    candidates: tuple[ProposedCandidate, ...] = ()
    rejections: tuple[ProposalRejection, ...] = ()
    version: str = PROPOSAL_VERSION

    @property
    def accepted_count(self) -> int:
        return len(self.candidates)

    @property
    def rejected_count(self) -> int:
        return len(self.rejections)


@dataclass(frozen=True)
class _Context:
    experiment_id: str
    subagent_id: str
    baseline_spec: Mapping[str, Any]
    case_ids: frozenset[str]
    failing_case_ids: frozenset[str]
    allowed_tools: frozenset[str] | None
    known_rubric_ids: frozenset[str] | None
    max_candidates: int


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _str_list(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    items: list[str] = []
    for item in value:
        text = item.strip() if isinstance(item, str) else ""
        if text and text not in items:
            items.append(text)
    return items


def _canonical_spec(spec: Mapping[str, Any]) -> str:
    """规范化用于哈希与去重：工具顺序不算差异，其余按字段顺序固定。"""
    normalized: dict[str, Any] = {}
    for key in ("instructions", "toolNames", "maxSteps", "executionStrategy"):
        if key not in spec:
            continue
        value = spec[key]
        normalized[key] = sorted(value) if key == "toolNames" else value
    return json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(spec: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_spec(spec).encode("utf-8")).hexdigest()


def _candidate_id(experiment_id: str, subagent_id: str, spec: Mapping[str, Any]) -> str:
    seed = f"{experiment_id}|{subagent_id}|{_canonical_spec(spec)}"
    return "rsi-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]


def _same_value(field_name: str, left: Any, right: Any) -> bool:
    if field_name == "toolNames":
        return sorted(_str_list(left)) == sorted(_str_list(right))
    return left == right


def _truncate_diff(text: str) -> str:
    lines = text.splitlines()
    if len(lines) <= MAX_DIFF_LINES:
        return text
    kept = lines[:MAX_DIFF_LINES]
    kept.append(f"... diff 已截断（共 {len(lines)} 行，完整新内容见 specOverride）")
    return "\n".join(kept)


def _instructions_diff(before: str, after: str) -> str:
    if before == after:
        return ""
    diff = difflib.unified_diff(
        before.splitlines(),
        after.splitlines(),
        fromfile="baseline/instructions",
        tofile="candidate/instructions",
        lineterm="",
        n=2,
    )
    return _truncate_diff("\n".join(diff))


def _normalize_attribution(value: object) -> tuple[dict, list[str]]:
    """归因必须是对象且带证据；字符串归因视为无效（无法核查）。"""
    if not isinstance(value, dict):
        return {}, ["attribution 必须是对象，含 symptom 与 evidenceCaseIds"]
    symptom = _text(value.get("symptom") or value.get("problem"), 500)
    evidence = _str_list(value.get("evidenceCaseIds") or value.get("evidence_case_ids"))
    codes: list[str] = []
    if not symptom:
        codes.append("缺少 symptom（问题现象）")
    if not evidence:
        codes.append("缺少 evidenceCaseIds（引用失败 case）")
    attribution: dict[str, Any] = {"symptom": symptom, "evidenceCaseIds": evidence}
    cause = _text(value.get("cause") or value.get("rootCause"), 500)
    if cause:
        attribution["cause"] = cause
    confidence = value.get("confidence")
    if isinstance(confidence, (int, float)) and not isinstance(confidence, bool):
        attribution["confidence"] = max(0.0, min(1.0, float(confidence)))
    return attribution, codes


def _normalize_rationale(value: object) -> dict[str, str]:
    """归一成 field → reason。接受 [{field,reason}] / {field: reason} / 字符串三种写法。"""
    if isinstance(value, str):
        text = value.strip()
        return {"*": text} if text else {}
    if isinstance(value, dict):
        return {
            str(key).strip(): str(item).strip()
            for key, item in value.items()
            if isinstance(key, str) and isinstance(item, str) and item.strip()
        }
    if isinstance(value, (list, tuple)):
        result: dict[str, str] = {}
        for item in value:
            if not isinstance(item, dict):
                continue
            field_name = _text(item.get("field"), 64)
            reason = _text(item.get("reason") or item.get("why"), 800)
            if field_name and reason:
                result[field_name] = reason
        return result
    return {}


def _normalize_impact(value: object) -> tuple[dict, list[str]]:
    if not isinstance(value, dict):
        return {}, ["expectedImpact 必须是对象"]
    impact: dict[str, Any] = {
        "targetCaseIds": _str_list(value.get("targetCaseIds") or value.get("target_case_ids")),
        "targetRubricIds": _str_list(value.get("targetRubricIds") or value.get("target_rubric_ids")),
        "expectedDirection": _text(value.get("expectedDirection"), 16).lower() or "improve",
        "risks": _str_list(value.get("risks")),
        "costNote": _text(value.get("costNote"), 300),
    }
    codes: list[str] = []
    if not impact["targetCaseIds"] and not impact["targetRubricIds"]:
        codes.append("expectedImpact 需要至少一个 targetCaseIds 或 targetRubricIds")
    if impact["expectedDirection"] not in ALLOWED_DIRECTIONS:
        codes.append("expectedDirection 仅支持 improve / hold / mixed")
    return impact, codes


def _changes_of(raw: Mapping[str, Any]) -> object:
    for key in ("changes", "specOverride", "spec_override", "spec"):
        if key in raw:
            return raw[key]
    return None


def _title_of(raw: Mapping[str, Any], index: int) -> str:
    return _text(raw.get("title") or raw.get("name"), MAX_TITLE_CHARS) or f"候选 {index + 1}"


def _reject(
    title: str,
    codes: Iterable[str],
    message: str,
    raw_spec: object,
) -> ProposalRejection:
    return ProposalRejection(
        title=title,
        codes=tuple(dict.fromkeys(codes)),
        message=message,
        spec_override=raw_spec if isinstance(raw_spec, dict) else {},
    )


def _reduce_candidate(
    raw: object,
    index: int,
    ctx: _Context,
    seen_fingerprints: set[str],
) -> ProposedCandidate | ProposalRejection:
    if not isinstance(raw, dict):
        return _reject(f"候选 {index + 1}", (REJECT_MALFORMED,), "候选必须是对象", {})

    title = _title_of(raw, index)
    raw_changes = _changes_of(raw)
    if not isinstance(raw_changes, dict) or not raw_changes:
        return _reject(title, (REJECT_MALFORMED,), "缺少 changes（specOverride）对象", raw_changes)

    # 1) 归因与证据：先查，避免为一条编造证据的提案继续做后面所有校验。
    attribution, attribution_errors = _normalize_attribution(raw.get("attribution"))
    if attribution_errors:
        return _reject(title, (REJECT_ATTRIBUTION_MISSING,), "；".join(attribution_errors), raw_changes)

    unknown_evidence = sorted(set(attribution["evidenceCaseIds"]) - ctx.case_ids)
    if unknown_evidence:
        return _reject(
            title,
            (REJECT_UNKNOWN_CASE,),
            "归因引用了本轮未观测到的 case：" + ", ".join(unknown_evidence),
            raw_changes,
        )
    if ctx.failing_case_ids and not (set(attribution["evidenceCaseIds"]) & ctx.failing_case_ids):
        return _reject(
            title,
            (REJECT_ATTRIBUTION_NOT_GROUNDED,),
            "归因未引用任何失败 case，属于无证据改动",
            raw_changes,
        )

    # 2) 只保留真正改动的字段；工具仅顺序不同不算改动。
    delta_fields: list[str] = []
    for key, value in raw_changes.items():
        if not isinstance(key, str):
            continue
        if key in ctx.baseline_spec and _same_value(key, ctx.baseline_spec[key], value):
            continue
        delta_fields.append(key)
    if not delta_fields:
        return _reject(title, (REJECT_NO_CHANGE,), "候选与基线完全一致，不构成改动", raw_changes)

    # 3) 冻结边界与工具授权：用校验器给出的规范化结果作为唯一落地版本。
    boundary = validate_candidate_spec(raw_changes, allowed_tools=ctx.allowed_tools)
    if not boundary.ok:
        return _reject(
            title,
            (REJECT_BOUNDARY,),
            "；".join(f"{item.field or 'spec'}: {item.message}" for item in boundary.violations),
            raw_changes,
        )
    spec_override = boundary.sanitized

    fingerprint = _fingerprint(spec_override)
    if fingerprint in seen_fingerprints:
        return _reject(title, (REJECT_DUPLICATE,), "与本次提案中其它候选内容重复", raw_changes)

    # 4) 逐字段理由：可优化字段有限，一条笼统理由不能覆盖多字段改动。
    rationale_map = _normalize_rationale(raw.get("rationale") or raw.get("reasons"))
    missing_reasons = [name for name in delta_fields if name not in rationale_map]
    if missing_reasons:
        return _reject(
            title,
            (REJECT_RATIONALE_MISSING,),
            "以下字段缺少变更理由：" + ", ".join(missing_reasons),
            raw_changes,
        )

    # 5) 预期影响面：目标 case / rubric 必须落在真实集合内。
    impact, impact_errors = _normalize_impact(raw.get("expectedImpact") or raw.get("expected_impact"))
    if impact_errors:
        return _reject(title, (REJECT_IMPACT_MISSING,), "；".join(impact_errors), raw_changes)
    unknown_targets = sorted(set(impact["targetCaseIds"]) - ctx.case_ids)
    if unknown_targets:
        return _reject(
            title,
            (REJECT_UNKNOWN_CASE,),
            "预期影响面引用了未观测到的 case：" + ", ".join(unknown_targets),
            raw_changes,
        )
    if ctx.known_rubric_ids is not None:
        unknown_rubrics = sorted(set(impact["targetRubricIds"]) - ctx.known_rubric_ids)
        if unknown_rubrics:
            return _reject(
                title,
                (REJECT_UNKNOWN_RUBRIC,),
                "预期影响面引用了未知 rubric：" + ", ".join(unknown_rubrics),
                raw_changes,
            )

    seen_fingerprints.add(fingerprint)

    diffs: list[FieldDelta] = []
    for name in delta_fields:
        before = ctx.baseline_spec.get(name)
        after = spec_override.get(name, raw_changes.get(name))
        if name == "instructions":
            diffs.append(
                FieldDelta(
                    field=name,
                    before_chars=len(before or ""),
                    after_chars=len(after or ""),
                    unified_diff=_instructions_diff(before or "", after or ""),
                )
            )
        else:
            diffs.append(
                FieldDelta(
                    field=name,
                    before=before,
                    after=after,
                    before_chars=len(before) if isinstance(before, (list, str)) else 0,
                    after_chars=len(after) if isinstance(after, (list, str)) else 0,
                )
            )

    rationale = [{"field": name, "reason": rationale_map[name]} for name in delta_fields]
    return ProposedCandidate(
        candidate_id=_candidate_id(ctx.experiment_id, ctx.subagent_id, spec_override),
        title=title,
        spec_override=spec_override,
        changed_fields=tuple(delta_fields),
        diff=tuple(diffs),
        rationale=tuple(rationale),
        attribution=attribution,
        expected_impact=impact,
        fingerprint=fingerprint,
        requires_manual_review="instructions" in spec_override,
    )


def reduce_proposal(
    payload: object,
    *,
    experiment_id: str,
    subagent_id: str,
    baseline_spec: Mapping[str, Any],
    observations: Sequence[TraceObservation],
    allowed_tools: frozenset[str] | None = None,
    known_rubric_ids: frozenset[str] | None = None,
    max_candidates: int = 3,
) -> ProposalOutcome:
    """把模型输出归约成"可用候选 + 拒绝记录"。任何单条候选的问题都不影响其它候选。"""

    if not experiment_id.strip():
        raise ProposalFormatError("experimentId 不能为空")
    if not subagent_id.strip():
        raise ProposalFormatError("subagentId 不能为空")

    limit = max(1, min(int(max_candidates), MAX_CANDIDATES_HARD_LIMIT))

    if isinstance(payload, list):
        raw_candidates: list[object] = list(payload)
    elif isinstance(payload, dict):
        candidate_value = payload.get("candidates")
        if not isinstance(candidate_value, (list, tuple)):
            raise ProposalFormatError("提案输出缺少 candidates 数组")
        raw_candidates = list(candidate_value)
    else:
        raise ProposalFormatError("提案输出必须是对象或数组")

    case_ids = frozenset(item.case_id for item in observations)
    ctx = _Context(
        experiment_id=experiment_id,
        subagent_id=subagent_id,
        baseline_spec=baseline_spec,
        case_ids=case_ids,
        failing_case_ids=frozenset(item.case_id for item in observations if item.failed),
        allowed_tools=allowed_tools,
        known_rubric_ids=known_rubric_ids,
        max_candidates=limit,
    )

    candidates: list[ProposedCandidate] = []
    rejections: list[ProposalRejection] = []
    seen: set[str] = set()

    for index, raw in enumerate(raw_candidates):
        if len(candidates) >= limit:
            rejections.append(
                _reject(
                    _title_of(raw, index) if isinstance(raw, dict) else f"候选 {index + 1}",
                    (REJECT_BUDGET,),
                    f"超出本轮候选预算（上限 {limit} 个）",
                    _changes_of(raw) if isinstance(raw, dict) else {},
                )
            )
            continue
        outcome = _reduce_candidate(raw, index, ctx, seen)
        if isinstance(outcome, ProposedCandidate):
            candidates.append(outcome)
        else:
            rejections.append(outcome)

    return ProposalOutcome(candidates=tuple(candidates), rejections=tuple(rejections))


__all__ = [
    "ALLOWED_DIRECTIONS",
    "MAX_CANDIDATES_HARD_LIMIT",
    "PROPOSAL_VERSION",
    "FieldDelta",
    "ProposalFormatError",
    "ProposalOutcome",
    "ProposalRejection",
    "ProposedCandidate",
    "TraceObservation",
    "reduce_proposal",
]
