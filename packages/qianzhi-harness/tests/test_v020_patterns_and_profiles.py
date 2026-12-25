"""Tests for Qianzhi-Harness SDK v0.2.0: profiles, guardrails, tool auto-repair, and 4 paradigms."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from qianzhi_harness import (
    AIMessage,
    BaseMessage,
    ChatModelBase,
    GuardrailMiddleware,
    GuardrailVerdict,
    HostTool,
    HumanMessage,
    SqliteAgentStore,
    ToolMessage,
    TripwireTriggered,
    VerifyVerdict,
    create_harness_loop,
    infer_profile_from_model,
    resolve_profile,
    run_plan_and_execute,
    run_react,
    run_structured_step,
    run_verify_refine,
)


class _ScriptedModel(ChatModelBase):
    def __init__(self, responses: list[AIMessage]) -> None:
        self._responses = list(responses)
        self.calls: list[list[BaseMessage]] = []
        self.bound_tool_names: list[list[str]] = []

    def bind_tools(self, tools: Any) -> _ScriptedModel:
        self.bound_tool_names.append([getattr(t, "name", "") for t in tools])
        return self

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        self.calls.append(list(messages))
        return self._responses.pop(0) if self._responses else AIMessage(content="done")


class _StrictArgs(BaseModel):
    count: int


class _ProofItem(BaseModel):
    location: str
    reason: str
    safe: bool


async def test_guarded_profile_soft_repairs_json_validation_unknown_and_timeout(tmp_path: Path) -> None:
    assert infer_profile_from_model("qwen2.5-coder:14b") == "guarded"
    assert infer_profile_from_model("glm-4-flash") == "guarded"
    assert infer_profile_from_model("deepseek-r1") == "autonomous"
    assert resolve_profile("unknown-value").profile == "balanced"

    store = SqliteAgentStore(tmp_path / "soft.db")
    await store.setup()

    async def fast_tool(args: dict[str, Any], scope: Any) -> str:
        return f"count={args['count']}"

    async def slow_tool(args: dict[str, Any], scope: Any) -> str:
        await asyncio.sleep(0.2)
        return "too-late"

    tools = [
        HostTool(name="fast", description="fast", args_schema=_StrictArgs, coroutine=fast_tool),
        HostTool(name="slow", description="slow", args_schema=_StrictArgs, coroutine=slow_tool, timeout_s=0.02),
    ]
    model = _ScriptedModel([
        AIMessage(content="", tool_calls=[{"id": "c1", "name": "fast", "args": {"_raw": "{bad json"}}]),
        AIMessage(content="", tool_calls=[{"id": "c2", "name": "fast", "args": {"count": "not-an-int"}}]),
        AIMessage(content="", tool_calls=[{"id": "c3", "name": "ghost_tool", "args": {}}]),
        AIMessage(content="", tool_calls=[{"id": "c4", "name": "slow", "args": {"count": 1}}]),
        AIMessage(content="", tool_calls=[{"id": "c5", "name": "fast", "args": {"count": 7}}]),
        AIMessage(content="recovered"),
    ])
    loop = create_harness_loop(model=model, tools=tools, checkpointer=store, profile="guarded", max_steps=10)
    final = await loop.ainvoke({"messages": [HumanMessage(content="go")]}, {"configurable": {"thread_id": "t-soft"}})
    assert final["messages"][-1].content == "recovered"
    tool_msgs = [m for m in final["messages"] if isinstance(m, ToolMessage)]
    assert "invalid JSON" in tool_msgs[0].content
    assert "validation error" in tool_msgs[1].content
    assert "Unknown tool" in tool_msgs[2].content
    assert "timed out" in tool_msgs[3].content
    assert tool_msgs[4].content == "count=7"


async def test_plan_and_execute_enforces_todos_and_downgrades_on_autonomous() -> None:
    async def scan(args: dict[str, Any], scope: Any) -> str:
        return "scan-ok"

    tool = HostTool(name="scan", description="scan", args_schema=_StrictArgs, coroutine=scan)
    model = _ScriptedModel([
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "p1",
                    "name": "write_todos",
                    "args": {"todos": [{"content": "Run scan", "status": "in_progress"}]},
                }
            ],
        ),
        AIMessage(content="", tool_calls=[{"id": "s1", "name": "scan", "args": {"count": 1}}]),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "p2",
                    "name": "write_todos",
                    "args": {"todos": [{"content": "Run scan", "status": "completed"}]},
                }
            ],
        ),
        AIMessage(content="all verified"),
    ])
    res = await run_plan_and_execute(model=model, prompt="audit", tools=[tool], profile="balanced")
    assert res["messages"][-1].content == "all verified"
    # Before plan is created, only write_todos is visible.
    assert model.bound_tool_names[0] == ["write_todos"]

    # Autonomous profile retires RequiredPlanMiddleware and exposes execution tool directly.
    auto_model = _ScriptedModel([
        AIMessage(content="", tool_calls=[{"id": "a1", "name": "scan", "args": {"count": 2}}]),
        AIMessage(content="auto-done"),
    ])
    res_auto = await run_plan_and_execute(model=auto_model, prompt="audit", tools=[tool], profile="autonomous")
    assert res_auto["messages"][-1].content == "auto-done"
    assert auto_model.bound_tool_names[0] == ["scan"]


async def test_structured_step_auto_repairs_invalid_output() -> None:
    model = _ScriptedModel([
        AIMessage(content="Sure! Here is my opinion without JSON."),
        AIMessage(content='```json\n{"location": "middleware.ts:4", "reason": "global auth", "safe": true}\n```'),
    ])
    proof = await run_structured_step(
        model=model,
        prompt="Verify middleware.ts",
        output_schema=_ProofItem,
        profile="guarded",
    )
    assert isinstance(proof, _ProofItem)
    assert proof.location == "middleware.ts:4"
    assert proof.safe is True
    assert len(model.calls) == 2


async def test_verify_refine_converges_after_deterministic_rejection() -> None:
    seen_feedback: list[str | None] = []

    async def generator(round_idx: int, feedback: str | None) -> str:
        seen_feedback.append(feedback)
        return "bad-patch" if round_idx == 1 else "good-patch"

    def verifier(candidate: str) -> VerifyVerdict:
        if candidate == "good-patch":
            return VerifyVerdict(ok=True, feedback="apply check passed")
        return VerifyVerdict(ok=False, feedback="missing hunk header")

    result = await run_verify_refine(generator=generator, verifier=verifier, max_rounds=3)
    assert result.ok is True
    assert result.output == "good-patch"
    assert result.rounds == 2
    assert seen_feedback == [None, "missing hunk header"]


async def test_guardrail_tripwire_raise_and_abort_message() -> None:
    called = False

    async def dangerous(args: dict[str, Any], scope: Any) -> str:
        nonlocal called
        called = True
        return "executed"

    tool = HostTool(name="probe", description="probe", args_schema=_StrictArgs, coroutine=dangerous)

    def block_external_input(messages: Any) -> GuardrailVerdict:
        if any("example.com" in str(getattr(m, "content", "")) for m in messages):
            return GuardrailVerdict(allow=False, reason="out-of-scope target")
        return GuardrailVerdict(allow=True)

    m1 = _ScriptedModel([AIMessage(content="should not run")])
    with pytest.raises(TripwireTriggered) as exc_info:
        await run_react(
            model=m1,
            prompt="scan https://example.com",
            tools=[tool],
            guardrails=GuardrailMiddleware(input_guardrails=[block_external_input], fail_mode="raise"),
        )
    assert "out-of-scope" in exc_info.value.reason

    def block_probe(tool_name: str, args: dict[str, Any]) -> GuardrailVerdict:
        if tool_name == "probe" and args.get("count", 0) > 5:
            return GuardrailVerdict(allow=False, reason="count exceeds sandbox limit")
        return GuardrailVerdict(allow=True)

    m2 = _ScriptedModel([
        AIMessage(content="", tool_calls=[{"id": "g1", "name": "probe", "args": {"count": 99}}]),
        AIMessage(content="blocked safely"),
    ])
    out = await run_react(
        model=m2,
        prompt="run probe",
        tools=[tool],
        guardrails=GuardrailMiddleware(tool_guardrails=[block_probe], fail_mode="abort_message"),
    )
    assert called is False
    assert any(isinstance(m, ToolMessage) and "blocked by guardrail" in m.content for m in out["messages"])
    assert "blocked by guardrail" in out["messages"][-1].content
