import asyncio

from pydantic import BaseModel

from app.core.agent.plan_runtime import (
    PlanRuntimeState,
    PlanStepObservation,
    PlanVerifierRegistry,
    compact_plan_execution_messages,
    create_default_plan_verifier_registry,
    judge_plan_completion,
    observation_from_tool_result,
    render_plan_ledger,
)
from app.core.agent.runtime import AgentRuntime
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest


class _NoInput(BaseModel):
    pass


def _plan() -> dict:
    return {
        "objective": "完成复杂任务",
        "steps": [
            {"id": "P1", "description": "读取", "successCriteria": "取得证据"},
            {"id": "P2", "description": "写入", "successCriteria": "验证结果"},
        ],
        "successCriteria": ["完整交付"],
    }


def test_runtime_advances_only_after_verifier_passes() -> None:
    state = PlanRuntimeState.from_plan(_plan())
    state.start_current_step()
    state.apply_observation(PlanStepObservation(outcome="partial", stateChanged=True, retryable=True))
    assert state.current_step_index == 0
    assert state.steps[0].status == "ready"

    state.start_current_step()
    state.apply_observation(PlanStepObservation(outcome="passed", stateChanged=True))
    assert state.current_step_index == 1
    assert state.steps[0].status == "done"
    assert state.steps[1].status == "ready"


def test_runtime_preserves_blocked_step_without_advancing() -> None:
    state = PlanRuntimeState.from_plan(_plan())
    state.start_current_step()
    state.apply_observation(PlanStepObservation(outcome="blocked", stateChanged=False))
    assert state.current_step_index == 0
    assert state.steps[0].status == "blocked"


def test_tool_adapter_prefers_domain_verification() -> None:
    observation = observation_from_tool_result(
        {"ok": True, "data": {"verification": {"passed": False, "checks": [{"name": "url", "passed": False}]}}}
    )
    assert observation.outcome == "failed"
    assert observation.failure_code == "verification_failed"


def test_tool_adapter_never_treats_partial_as_passed() -> None:
    observation = observation_from_tool_result(
        {"ok": True, "data": {"status": "partial", "reasonCode": "bounded_healing"}}
    )
    assert observation.outcome == "partial"


def test_runtime_detects_repeated_action_without_state_progress() -> None:
    state = PlanRuntimeState.from_plan(_plan())
    for _ in range(3):
        state.record_action_fingerprint("work", {"target": "same"})
        state.apply_observation(PlanStepObservation(outcome="partial", stateChanged=False, retryable=True))
    assert state.is_repeating() is True
    assert state.stagnant_observations == 3


def test_replan_preserves_completed_steps_and_replaces_only_remaining_work() -> None:
    state = PlanRuntimeState.from_plan(_plan())
    state.start_current_step()
    state.apply_observation(PlanStepObservation(outcome="passed", stateChanged=True))
    state.apply_revised_plan(
        {
            "objective": "完成修订任务",
            "steps": [
                {"id": "P1", "description": "不应覆盖", "successCriteria": "不应执行"},
                {"id": "P2b", "description": "修复后写入", "successCriteria": "验证结果"},
            ],
        }
    )
    assert state.steps[0].id == "P1"
    assert state.steps[0].description == "读取"
    assert state.steps[0].status == "done"
    assert state.current_step().id == "P2b"
    assert state.plan_version == 2


def test_verifier_registry_and_final_judge_require_verified_steps() -> None:
    state = PlanRuntimeState.from_plan(_plan())
    registry = PlanVerifierRegistry()
    state.start_current_step()
    observation = registry.verify("unknown", state.current_step(), [{"ok": True, "data": {}}])
    state.apply_observation(observation)
    assert judge_plan_completion(state).passed is False

    state.start_current_step()
    state.apply_observation(PlanStepObservation(outcome="passed", stateChanged=True))
    judgement = judge_plan_completion(state)
    assert judgement.passed is True
    assert judgement.completed_steps == 2


def test_super_agent_plan_mode_uses_runtime_owned_global_plan(monkeypatch) -> None:
    registry = AgentToolRegistry()
    executions = 0

    async def execute(_payload, _session):
        nonlocal executions
        executions += 1
        return AgentToolExecutionResult(ok=True, summary="证据已取得")

    registry.register(
        AgentToolDefinition(
            name="work",
            title="执行",
            description="执行全局计划步骤",
            category="test",
            input_model=_NoInput,
            executor=execute,
            defer_loading=False,
        )
    )

    async def load_registry(**_kwargs):
        return registry

    async def planner(**_kwargs):
        return (
            {
                "objective": "完成全局任务",
                "steps": [{"id": "G1", "description": "取得证据", "successCriteria": "工具成功"}],
                "successCriteria": ["完成交付"],
            },
            "",
            {"prompt": 2, "completion": 1, "total": 3},
            "model",
        )

    calls = 0

    async def model(messages, *_args, **_kwargs):
        nonlocal calls
        calls += 1
        current_step_prompts = [
            item.get("content", "")
            for item in messages
            if item.get("role") == "system" and "Plan-and-Execute" in item.get("content", "")
        ]
        if calls == 1:
            assert current_step_prompts and '"id": "G1"' in current_step_prompts[-1]
            return "", {}, [{"id": "global-1", "name": "work", "arguments": {}}], "tool_calls"
        assert "所有计划步骤均已完成" in current_step_prompts[-1]
        return "全局任务完成", {}, [], "stop"

    monkeypatch.setattr("app.core.agent.runtime.load_agent_tool_registry", load_registry)
    monkeypatch.setattr("app.core.agent.runtime._request_subagent_plan", planner)
    runtime = AgentRuntime()
    monkeypatch.setattr(runtime, "_call_model_streaming", model)

    result = asyncio.run(
        runtime.run(
            AgentRuntimeRunRequest(
                messages=[AgentRuntimeMessage(role="user", content="完成复杂全局任务")],
                executionMode="plan_and_execute",
                maxSteps=3,
            )
        )
    )

    assert executions == 1
    assert result.status == "succeeded"
    assert result.structured["globalPlanRuntime"]["steps"][0]["status"] == "done"
    assert result.structured["finalJudge"]["passed"] is True


def test_plan_context_compacts_old_tool_payloads_but_keeps_recent_messages() -> None:
    messages = [
        {"role": "system", "content": "system"},
        {"role": "assistant", "content": "", "tool_calls": []},
        {
            "role": "tool",
            "tool_call_id": "old",
            "content": '{"ok":true,"summary":"完成","data":{"huge":"' + ("x" * 5000) + '"}}',
        },
        {"role": "user", "content": "recent"},
    ]
    compacted = compact_plan_execution_messages(messages, keep_recent=1)
    assert len(compacted[2]["content"]) < 1000
    assert '"compacted": true' in compacted[2]["content"]
    assert compacted[-1] == messages[-1]

    state = PlanRuntimeState.from_plan(_plan())
    state.confirmed_facts.append({"name": "fact"})
    assert "confirmedFacts" in render_plan_ledger(state)


def test_domain_verifiers_reject_rpa_partial_and_workflow_dag_failure() -> None:
    registry = create_default_plan_verifier_registry()
    step = PlanRuntimeState.from_plan(_plan()).current_step()
    rpa = registry.verify(
        "rpa",
        step,
        [{"ok": True, "data": {"status": "partial", "reasonCode": "bounded_healing"}}],
    )
    assert rpa.outcome == "partial"

    workflow = registry.verify(
        "workflow",
        step,
        [{
            "ok": True,
            "data": {
                "executionReport": {
                    "dagIssues": ["missing edge"],
                    "dagValidation": {"checked": True, "ok": False},
                }
            },
        }],
    )
    assert workflow.outcome == "failed"
    assert workflow.requires_replan is True
