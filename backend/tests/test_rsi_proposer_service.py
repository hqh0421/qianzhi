"""提案器服务测试：验证模型调用与"代码判定"的接缝，不消耗真实额度。"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.core.agent.rsi.proposal import ProposalFormatError, TraceObservation
from app.services import harness_rsi_proposer_service as service
from app.services.harness_rsi_proposer_service import (
    UnknownSubagentError,
    load_baseline_spec,
    propose_candidates,
)

OBSERVATIONS = [TraceObservation(case_id="case-1", outcome="fail", reason_codes=("no_source",))]


def _payload(tool_names: list[str] | None = None, instructions: str = "新指令：逐条给出链接。") -> dict:
    return {
        "candidates": [
            {
                "title": "补引用要求",
                "attribution": {"symptom": "无来源", "evidenceCaseIds": ["case-1"]},
                "changes": {
                    "instructions": instructions,
                    **({"toolNames": tool_names} if tool_names is not None else {}),
                },
                "rationale": (
                    [{"field": "instructions", "reason": "把来源要求写成硬动作"}]
                    + ([{"field": "toolNames", "reason": "收窄工具"}] if tool_names is not None else [])
                ),
                "expectedImpact": {"targetCaseIds": ["case-1"], "expectedDirection": "improve"},
            }
        ]
    }


class FakeProvider:
    def __init__(self, payload: object | str):
        self.calls: list[dict] = []
        self._text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)

    async def chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=self._text)


async def _propose(provider, **kwargs):
    return await propose_candidates(
        None,
        workspace_id="ws-1",
        subagent_id=kwargs.pop("subagent_id", "research"),
        experiment_id="exp-1",
        observations=kwargs.pop("observations", OBSERVATIONS),
        provider=provider,
        **kwargs,
    )


async def test_generates_candidate_with_injected_provider():
    provider = FakeProvider(_payload())
    result = await _propose(provider)

    assert result.model == "injected"
    assert result.outcome.accepted_count == 1
    candidate = result.outcome.candidates[0]
    assert candidate.changed_fields == ("instructions",)
    assert candidate.requires_manual_review is True


async def test_prompt_carries_baseline_and_constraints():
    provider = FakeProvider(_payload())
    await _propose(provider)

    user_payload = json.loads(provider.calls[0]["messages"][1]["content"])
    assert user_payload["baselineSpec"]["toolNames"] == load_baseline_spec("research")["toolNames"]
    assert "case-1" == user_payload["traceSummary"][0]["caseId"]
    assert user_payload["constraints"]["allowedFields"] == [
        "instructions",
        "toolNames",
        "maxSteps",
        "executionStrategy",
    ]
    assert provider.calls[0]["response_format"] == {"type": "json_object"}


async def test_allowed_tools_are_intersected_not_extended():
    # 调用方只能收窄授权范围：这里把范围收到 web_search，提案里带 web_fetch 应被拒。
    provider = FakeProvider(_payload(tool_names=["web_search", "web_fetch"]))
    result = await _propose(provider, allowed_tool_names=["web_search"])

    assert result.outcome.accepted_count == 0
    assert result.outcome.rejections[0].codes == ("boundary_violation",)
    assert "web_fetch" in result.outcome.rejections[0].message


async def test_allowed_tools_cannot_grant_new_tool():
    # 即使调用方把未授权工具写进 allowedToolNames，也不会被并入授权集合。
    provider = FakeProvider(_payload(tool_names=["python_exec"]))
    result = await _propose(provider, allowed_tool_names=["python_exec"])

    assert result.outcome.accepted_count == 0
    assert result.outcome.rejections[0].codes == ("boundary_violation",)


async def test_invalid_json_raises_format_error():
    provider = FakeProvider("这不是 JSON")
    with pytest.raises(ProposalFormatError):
        await _propose(provider)


async def test_unknown_subagent_raises_unknown():
    provider = FakeProvider(_payload())
    with pytest.raises(UnknownSubagentError):
        await _propose(provider, subagent_id="not-a-subagent")


async def test_rejections_are_returned_alongside_candidates():
    payload = _payload()
    payload["candidates"].append(
        {
            "title": "越界提案",
            "attribution": {"symptom": "想改工作流", "evidenceCaseIds": ["case-1"]},
            "changes": {"workflowRefs": ["wf-1"]},
            "rationale": {"workflowRefs": "直接编排"},
            "expectedImpact": {"targetCaseIds": ["case-1"]},
        }
    )
    result = await _propose(FakeProvider(payload))

    assert result.outcome.accepted_count == 1
    assert result.outcome.rejections[0].codes == ("boundary_violation",)


async def test_no_model_configured_raises_unavailable(monkeypatch):
    class _NoConfigService:
        def __init__(self, session):  # noqa: ARG002 - 与真实服务签名一致
            pass

        async def get_default_config(self, model_type, workspace_id):  # noqa: ARG002
            return None

    monkeypatch.setattr("app.services.model_service.ModelConfigService", _NoConfigService)

    with pytest.raises(service.ProposalUnavailableError):
        await propose_candidates(
            None,
            workspace_id="ws-1",
            subagent_id="research",
            experiment_id="exp-1",
            observations=OBSERVATIONS,
        )
