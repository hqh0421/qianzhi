"""A1 regression: finalizer failure, primary failure, planner and synthesis hooks."""

import asyncio

import pytest

from app.core.agent.framework import AgentMiddleware
from app.core.agent.framework.lifecycle import AgentLifecycle, active_lifecycle, runtime_lifecycle
from app.core.agent.runtime import AgentRuntime
from app.schemas.agent_runtime import AgentRuntimeRunRequest, AgentRuntimeRunResponse


@pytest.mark.parametrize("primary_failure", [False, True])
def test_all_finalizers_run_and_original_failure_wins(primary_failure):
    cleanup, events = [], []

    class Earlier(AgentMiddleware):
        async def after_agent(self, context, state, result):
            cleanup.append("earlier")
            return result

    class Failing(AgentMiddleware):
        async def after_agent(self, context, state, result):
            cleanup.append("failing")
            raise ValueError("cleanup failure")

    class Runtime:
        @runtime_lifecycle
        async def run(self, request, **kwargs):
            if primary_failure:
                raise RuntimeError("original failure")
            return AgentRuntimeRunResponse(content="done", status="succeeded", model="mock", tokens={})

    async def exercise():
        error = RuntimeError if primary_failure else ValueError
        with pytest.raises(error, match="original failure" if primary_failure else "cleanup failure"):
            await Runtime().run(
                AgentRuntimeRunRequest(), middleware=[Earlier(), Failing()], progress_callback=events.append,
            )
        assert active_lifecycle.get() is None

    asyncio.run(exercise())
    assert cleanup == ["failing", "earlier"]
    assert events[-1]["phase"] == "finished"
    assert events[-1]["status"] == "failed"
    assert sum(e["phase"] == "finished" for e in events) == 1


@pytest.mark.parametrize("target", ["planner", "synthesis"])
def test_non_loop_model_calls_use_request_and_response_hooks(monkeypatch, target):
    from app.core.agent.subagent import _request_subagent_plan

    calls = []

    class Hooks(AgentMiddleware):
        async def on_model_request(self, context, request):
            calls.append("request")
            request["messages"].append({"role": "system", "content": "governed"})
            return request

        async def on_model_response(self, context, response):
            calls.append("response")
            return response

    async def model(messages, *args, **kwargs):
        assert messages[-1]["content"] == "governed"
        assert kwargs.get("tools") is None
        return "done", {}, [], "stop"

    runtime = AgentRuntime()
    monkeypatch.setattr("app.core.agent.subagent._call_subagent_model", model)
    monkeypatch.setattr(runtime, "_call_model", model)

    async def exercise():
        token = active_lifecycle.set(AgentLifecycle((Hooks(),), (), {"run_id": "test"}, "test"))
        try:
            if target == "planner":
                await _request_subagent_plan(system_prompt="plan", task="work", model_name="mock", model_config=None)
            else:
                await runtime._synthesize_final_answer(
                    messages=[], model_name="mock", model_config=None, request=AgentRuntimeRunRequest(),
                )
        finally:
            active_lifecycle.reset(token)

    asyncio.run(exercise())
    assert calls == ["request", "response"]
