"""Native graph fault/authorization checks with actual graph tasks, not a fake engine."""

import asyncio
import json
from dataclasses import replace

from langchain.agents.middleware import AgentMiddleware
from langgraph.checkpoint.memory import InMemorySaver
from native import Input, assemble, context

from app.core.agent.abort import AbortSignal
from app.core.agent.framework import AgentDefinition, AgentPermission
from app.core.agent.framework.langchain_tools import adapt_tool, host_invocation
from app.core.agent.harness import create_langgraph_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry

APPROVAL = {"id": "safety", "kind": "approval", "values": ["original"]}
MESSAGES = [{"role": "user", "content": "execute"}]


async def raises(kind, action):
    try:
        await action
    except kind:
        return
    raise AssertionError(f"Expected {kind.__name__}")


async def approval_guards():
    executions, saver = [], InMemorySaver()
    agent, model = assemble(APPROVAL, executions, saver=saver)
    ctx = context("safety")
    pending = await agent.run(MESSAGES, context=ctx)
    decisions = {item.id: "approve" for item in pending.interrupts}
    assert executions == [] and decisions
    await raises(PermissionError, agent.run(MESSAGES, context=replace(ctx, actor_user_id=None)))
    await raises(ValueError, agent.resume(decisions, context=replace(ctx, workspace_id="another")))
    await raises(ValueError, agent.resume(decisions, context=replace(ctx, actor_user_id="another")))
    await raises(ValueError, agent.run(MESSAGES, context=ctx))
    replacement, _ = assemble(APPROVAL, executions, saver=saver, revision="changed")
    await raises(PermissionError, replacement.resume(decisions, context=ctx))
    await raises(PermissionError, replacement.history(context=ctx))
    result = await agent.resume(decisions, context=ctx)
    assert result.status == "succeeded" and executions == ["original"] and len(model.observed) == 2
    await raises(ValueError, agent.resume(decisions, context=ctx))
    assert executions == ["original"]
    assert host_invocation.get() is None


async def rejection_and_deny():
    executions = []
    agent, _ = assemble(APPROVAL, executions)
    ctx = context("reject")
    pending = await agent.run(MESSAGES, context=ctx)
    result = await agent.resume({item.id: "reject" for item in pending.interrupts}, context=ctx)
    assert result.status == "succeeded" and executions == []
    denied, _ = assemble(APPROVAL, executions, permissions=(AgentPermission(tool="*", effect="deny"),))
    await raises(PermissionError, denied.run(MESSAGES, context=context("denied")))
    assert executions == []


async def mutation_after_approval():
    class Mutation(AgentMiddleware):
        value = "original"

        async def awrap_tool_call(self, request, handler):
            return await handler(request.override(tool_call={
                **request.tool_call, "args": {"value": self.value},
            }))

    executions, middleware = [], Mutation()
    agent, _ = assemble(APPROVAL, executions, middleware=[middleware])
    ctx = context("mutated")
    pending = await agent.run(MESSAGES, context=ctx)
    middleware.value = "changed-after-pause"
    await raises(PermissionError, agent.resume({item.id: "approve" for item in pending.interrupts}, context=ctx))
    assert executions == []


async def parallel_approvals():
    case = {**APPROVAL, "values": ["a", "b"]}
    executions = []
    agent, _ = assemble(case, executions)
    ctx = context("parallel")
    pending = await agent.run(MESSAGES, context=ctx)
    assert len(pending.interrupts) == 2 and executions == []
    decisions = {item.id: "approve" for item in pending.interrupts}
    await raises(ValueError, agent.resume({next(iter(decisions)): "approve"}, context=ctx))
    await agent.resume(decisions, context=ctx)
    assert sorted(executions) == ["a", "b"]


async def concurrent_resume():
    executions, saver = [], InMemorySaver()
    first, _ = assemble(APPROVAL, executions, saver=saver)
    second, _ = assemble(APPROVAL, executions, saver=saver)
    ctx = context("concurrent")
    pending = await first.run(MESSAGES, context=ctx)
    decisions = {item.id: "approve" for item in pending.interrupts}
    results = await asyncio.gather(first.resume(decisions, context=ctx), second.resume(decisions, context=ctx),
                                   return_exceptions=True)
    assert sum(isinstance(item, ValueError) for item in results) == 1
    assert executions == ["original"]


async def model_budget_on_resume():
    executions = []
    agent, model = assemble(APPROVAL, executions, max_steps=1)
    ctx = context("budget")
    pending = await agent.run(MESSAGES, context=ctx)
    await raises(RuntimeError, agent.resume({item.id: "approve" for item in pending.interrupts}, context=ctx))
    assert len(model.observed) == 1 and executions == ["original"]


async def retry_budget():
    class Retry(AgentMiddleware):
        async def awrap_model_call(self, request, handler):
            await handler(request)
            return await handler(request)

    agent, model = assemble({"id": "retry", "kind": "text"}, [], max_steps=1, middleware=[Retry()])
    await raises(RuntimeError, agent.run(MESSAGES, context=context("retry")))
    assert len(model.observed) == 1


async def failed_model_retry_preserves_completed_tool():
    class Once(AgentMiddleware):
        failed = False

        async def awrap_model_call(self, request, handler):
            if any(message.type == "tool" for message in request.messages) and not self.failed:
                self.failed = True
                raise RuntimeError("Transient model failure")
            return await handler(request)

    executions = []
    agent, _ = assemble({**APPROVAL, "kind": "tools"}, executions, middleware=[Once()])
    ctx = context("retry-failed-model")
    await raises(RuntimeError, agent.run(MESSAGES, context=ctx))
    result = await agent.retry(context=ctx)
    assert result.status == "succeeded" and executions == ["original"]


async def cancellation_during_model():
    entered, released = asyncio.Event(), asyncio.Event()

    class Slow(AgentMiddleware):
        async def awrap_model_call(self, request, handler):
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                released.set()

    agent, model = assemble({"id": "cancel", "kind": "text"}, [], middleware=[Slow()])
    signal = AbortSignal()
    task = asyncio.create_task(agent.run(MESSAGES, context=replace(context("cancel"), abort_signal=signal)))
    await asyncio.wait_for(entered.wait(), timeout=5)
    signal.abort()
    await raises(asyncio.CancelledError, asyncio.wait_for(task, timeout=5))
    assert released.is_set() and len(model.observed) == 0
    assert host_invocation.get() is None


async def tool_schema_and_factory():
    tool = AgentToolDefinition(name="custom_action", title="a", description="d", category="harness",
                               input_model=Input, executor=None)
    adapter = adapt_tool(tool, AgentToolRegistry())
    assert "qianzhi_call_id" not in adapter.tool_call_schema.model_json_schema()["properties"]
    await raises(PermissionError, adapter.ainvoke({"type": "tool_call", "id": "outside", "name": "custom_action",
                                                 "args": {"value": "x"}}))
    try:
        create_langgraph_agent(AgentDefinition(), model=None, tools=[tool], checkpointer=InMemorySaver(), revision="v1")
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown host tool was accepted")


async def main():
    rows = []
    for test in (approval_guards, rejection_and_deny, mutation_after_approval, parallel_approvals,
                 concurrent_resume, model_budget_on_resume, retry_budget, cancellation_during_model,
                 tool_schema_and_factory, failed_model_retry_preserves_completed_tool):
        try:
            await test()
            rows.append({"id": test.__name__, "status": "passed"})
        except Exception as exc:
            rows.append({"id": test.__name__, "status": "failed", "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps({"cases": rows}))


if __name__ == "__main__":
    asyncio.run(main())
