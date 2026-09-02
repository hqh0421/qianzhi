from types import SimpleNamespace

import pytest

from app.core.agent.acceptance import cognitive_review, compact_acceptance_payload, validate_subagent_result
from app.core.agent.subagent import SubAgentResult


def _result(**overrides):
    values = {
        "ok": True,
        "content": "已完成任务",
        "execution_report": {
            "agentName": "research",
            "ok": True,
            "successCount": 1,
            "failureCount": 0,
            "successes": [{"tool": "web_search", "summary": "找到证据"}],
            "failures": [],
            "errors": [],
        },
    }
    values.update(overrides)
    return SubAgentResult(**values)


def test_hard_gate_accepts_structured_result():
    assert validate_subagent_result(_result()).passed is True


def test_hard_gate_rejects_missing_contract_and_error_marker():
    result = _result(content="Traceback (most recent call last): boom", execution_report={})
    gate = validate_subagent_result(result)
    assert gate.passed is False
    assert any("缺少字段" in error for error in gate.errors)
    assert any("未处理错误" in error for error in gate.errors)


def test_compaction_does_not_forward_unbounded_content():
    payload = compact_acceptance_payload("目标", _result(content="x" * 5000))
    assert len(payload["executionSummary"]) == 2000
    assert len(payload["evidence"]) == 1


@pytest.mark.asyncio
async def test_mock_cognitive_review_is_deterministic():
    review = await cognitive_review(
        task="目标",
        result=_result(),
        model_config=SimpleNamespace(provider_id="mock", model="mock-agent"),
    )
    assert review.decision == "passed"
    assert review.confidence == 1.0
