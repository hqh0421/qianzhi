"""RSI 提案器归约层单测（FR-2/FR-3/FR-4）。

全部离线：不建库、不调模型。模型输出用固定 payload 模拟，验证的是"代码怎么判定"，
而不是"模型会不会写得好"。
"""

from __future__ import annotations

import pytest

from app.core.agent.rsi.proposal import (
    ProposalFormatError,
    TraceObservation,
    reduce_proposal,
)

BASELINE = {
    "instructions": "你是调研子代理。\n1. 优先一手来源。\n2. 结论标注日期。",
    "toolNames": ["web_search", "web_fetch"],
    "maxSteps": 15,
    "executionStrategy": "react",
}

OBSERVATIONS = [
    TraceObservation(case_id="case-1", outcome="fail", reason_codes=("no_source",), findings=("未给链接",)),
    TraceObservation(case_id="case-2", outcome="fail", reason_codes=("stale",)),
    TraceObservation(case_id="case-3", outcome="pass"),
]


def _candidate(**overrides) -> dict:
    payload = {
        "title": "强调引用完整性",
        "attribution": {
            "symptom": "结论无来源",
            "cause": "指令未强制逐条标注来源",
            "evidenceCaseIds": ["case-1"],
            "confidence": 0.7,
        },
        "changes": {"instructions": "你是调研子代理。\n1. 优先一手来源并逐条给出链接。\n2. 结论标注日期。"},
        "rationale": [{"field": "instructions", "reason": "把来源要求变成可检查动作"}],
        "expectedImpact": {
            "targetCaseIds": ["case-1"],
            "targetRubricIds": ["research-citation-integrity"],
            "expectedDirection": "improve",
            "risks": ["多读页面会增加耗时"],
        },
    }
    payload.update(overrides)
    return payload


def _reduce(payload, **kwargs):
    options = {
        "experiment_id": "exp-1",
        "subagent_id": "research",
        "baseline_spec": BASELINE,
        "observations": OBSERVATIONS,
        "allowed_tools": frozenset({"web_search", "web_fetch"}),
    }
    options.update(kwargs)
    return reduce_proposal(payload, **options)


def test_valid_candidate_is_accepted_with_diff():
    outcome = _reduce({"candidates": [_candidate()]})

    assert outcome.accepted_count == 1
    assert outcome.rejected_count == 0
    candidate = outcome.candidates[0]
    assert candidate.changed_fields == ("instructions",)
    assert candidate.requires_manual_review is True
    delta = candidate.diff[0]
    # instructions 不回传整段基线正文，但必须给出可读 diff
    assert delta.before is None and delta.after is None
    assert "+1. 优先一手来源并逐条给出链接。" in delta.unified_diff
    assert "-1. 优先一手来源。" in delta.unified_diff
    assert candidate.candidate_id.startswith("rsi-")
    assert len(candidate.fingerprint) == 64


def test_candidate_id_is_content_derived_and_stable():
    first = _reduce({"candidates": [_candidate()]})
    second = _reduce({"candidates": [_candidate()]})

    assert first.candidates[0].candidate_id == second.candidates[0].candidate_id


def test_identical_to_baseline_is_rejected_as_no_change():
    payload = _candidate(changes={"instructions": BASELINE["instructions"]})
    outcome = _reduce({"candidates": [payload]})

    assert outcome.accepted_count == 0
    assert outcome.rejections[0].codes == ("no_change",)


def test_tool_order_only_change_is_not_a_change():
    payload = _candidate(
        changes={"toolNames": ["web_fetch", "web_search"]},
        rationale={"toolNames": "调整顺序"},
    )
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("no_change",)


def test_unauthorized_tool_is_rejected_by_boundary():
    payload = _candidate(
        changes={"toolNames": ["web_search", "web_fetch", "python_exec"]},
        rationale={"toolNames": "想直接跑脚本"},
    )
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("boundary_violation",)
    assert "python_exec" in outcome.rejections[0].message


def test_out_of_scope_field_is_rejected_by_boundary():
    payload = _candidate(
        changes={"workflowRefs": ["wf-1"]},
        rationale={"workflowRefs": "想挂工作流"},
    )
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("boundary_violation",)
    assert "workflowRefs" in outcome.rejections[0].message


def test_missing_per_field_rationale_is_rejected():
    payload = _candidate(
        changes={"instructions": "新指令", "maxSteps": 20},
        rationale=[{"field": "instructions", "reason": "改写提示"}],
    )
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("rationale_missing",)
    assert "maxSteps" in outcome.rejections[0].message


def test_attribution_without_evidence_is_rejected():
    payload = _candidate(attribution={"symptom": "结论不好"})
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("attribution_missing",)


def test_attribution_citing_unknown_case_is_rejected():
    payload = _candidate(
        attribution={"symptom": "无来源", "evidenceCaseIds": ["case-x"]},
    )
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("unknown_case",)


def test_attribution_must_cite_a_failing_case():
    payload = _candidate(
        attribution={"symptom": "想优化", "evidenceCaseIds": ["case-3"]},
    )
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("attribution_not_grounded",)


def test_impact_without_target_is_rejected():
    payload = _candidate(expectedImpact={"expectedDirection": "improve"})
    outcome = _reduce({"candidates": [payload]})

    assert outcome.rejections[0].codes == ("expected_impact_missing",)


def test_unknown_rubric_is_rejected_when_rubric_set_is_known():
    payload = _candidate(
        expectedImpact={
            "targetRubricIds": ["research-imaginary"],
            "expectedDirection": "improve",
        }
    )
    outcome = _reduce(
        {"candidates": [payload]},
        known_rubric_ids=frozenset({"research-citation-integrity"}),
    )

    assert outcome.rejections[0].codes == ("unknown_rubric",)


def test_duplicate_candidates_keep_only_first():
    duplicate = _candidate(title="重复的同一改动")
    outcome = _reduce({"candidates": [_candidate(), duplicate]})

    assert outcome.accepted_count == 1
    assert outcome.rejections[0].codes == ("duplicate_candidate",)


def test_budget_overflow_is_reported_not_truncated():
    payloads = [
        _candidate(changes={"maxSteps": 16}, rationale={"maxSteps": "多一步"}),
        _candidate(changes={"maxSteps": 17}, rationale={"maxSteps": "多两步"}),
        _candidate(changes={"maxSteps": 18}, rationale={"maxSteps": "多三步"}),
    ]
    outcome = _reduce({"candidates": payloads}, max_candidates=2)

    assert outcome.accepted_count == 2
    assert [item.codes for item in outcome.rejections] == [("budget_exceeded",)]


def test_bad_candidate_does_not_block_good_one():
    outcome = _reduce({"candidates": [{"title": "空候选"}, _candidate()]})

    assert outcome.accepted_count == 1
    assert outcome.rejections[0].codes == ("malformed_candidate",)


def test_bare_list_payload_is_accepted():
    outcome = _reduce([_candidate()])

    assert outcome.accepted_count == 1


def test_non_object_payload_raises():
    with pytest.raises(ProposalFormatError):
        _reduce("not-json-object")


def test_missing_candidates_key_raises():
    with pytest.raises(ProposalFormatError):
        _reduce({"items": []})


def test_envelope_metadata_is_normalized():
    payload = _candidate(
        attribution={"problem": "无来源", "evidence_case_ids": ["case-1"], "rootCause": "指令太软"},
        expectedImpact={"target_case_ids": ["case-2"], "targetRubricIds": [], "expectedDirection": "IMPROVE"},
        rationale={"instructions": "把来源要求变成硬动作"},
    )
    candidate = _reduce({"candidates": [payload]}).candidates[0]

    assert candidate.attribution["symptom"] == "无来源"
    assert candidate.attribution["cause"] == "指令太软"
    assert candidate.expected_impact["expectedDirection"] == "improve"
    assert candidate.expected_impact["targetCaseIds"] == ["case-2"]
    assert candidate.rationale == ({"field": "instructions", "reason": "把来源要求变成硬动作"},)
