"""Native graph fault/authorization checks with actual graph tasks, not a fake engine."""

import asyncio
import json
from dataclasses import replace

from native import Input, assemble, context

from app.core.agent.abort import AbortSignal
from app.core.agent.engine import InMemoryCheckpointStore, Middleware
from app.core.agent.framework import AgentDefinition, AgentPermission
from app.core.agent.framework.host_tools import adapt_tool, host_invocation
from app.core.agent.harness import create_native_agent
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
    executions, saver = [], InMemoryCheckpointStore()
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
    # 上游形态经 awrap_tool_call 钩子在重放时改写工具入参；自研内核没有这个钩子
    # （工具入参由模型重放重发，不存在中间件篡改面）。等价改写：直接篡改挂起表里
    # 持久化的 approval_key，验证的是同一条不变量——审批决定与「这一次具体调用」
    # 绑定，键漂移即拒绝执行。
    executions, saver = [], InMemoryCheckpointStore()
    agent, _ = assemble(APPROVAL, executions, saver=saver)
    ctx = context("mutated")
    pending = await agent.run(MESSAGES, context=ctx)
    for thread_items in saver.pending.values():
        for payload in thread_items.values():
            payload["approval_key"] = "drifted-after-pause"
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
    executions, saver = [], InMemoryCheckpointStore()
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
    # 预算口径（Phase 3 起）：按「每轮运行」计——跨轮不清零，否则长会话在第 N 轮
    # 被永久卡死（HostModelBoundary 的 CrossTurn 语义，tests/test_native_budget_boundary
    # 已锁定）。本用例验证恢复路径：审批恢复拿到自己的每轮预算，副作用落地、
    # 正常收敛，而不是被上一轮的计数拒之门外。
    executions = []
    agent, model = assemble(APPROVAL, executions, max_steps=1)
    ctx = context("budget")
    pending = await agent.run(MESSAGES, context=ctx)
    assert executions == [] and len(model.observed) == 1
    result = await agent.resume({item.id: "approve" for item in pending.interrupts}, context=ctx)
    assert result.status == "succeeded"
    assert executions == ["original"], "恢复必须先落地已批准的副作用"
    assert result.content == "done:original"
    assert len(model.observed) == 2, "恢复后的运行按每轮预算重新起算"


async def retry_budget():
    class Retry(Middleware):
        async def awrap_model_call(self, request, handler):
            await handler(request)
            return await handler(request)

    agent, model = assemble({"id": "retry", "kind": "text"}, [], max_steps=1, middleware=[Retry()])
    # 重试中间件想二次调用模型：预算边界把它拦下（不再抛错），第二次调用不发生。
    result = await agent.run(MESSAGES, context=context("retry"))
    assert len(model.observed) == 1, "预算必须拦住重试中间件的第二次模型调用"
    assert result.status == "succeeded" and "任务未完整完成" in result.content


async def failed_model_retry_preserves_completed_tool():
    class Once(Middleware):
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

    class Slow(Middleware):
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
    # 新内核把取消/超时收敛为 aborted 终态：运行入口正常返回、结果对象
    # status="aborted"，不让裸异常逃逸（与 workspace deadline→aborted 映射一致）。
    result = await asyncio.wait_for(task, timeout=5)
    assert result.status == "aborted"
    assert released.is_set() and len(model.observed) == 0
    assert host_invocation.get() is None


async def tool_schema_and_factory():
    tool = AgentToolDefinition(name="custom_action", title="a", description="d", category="harness",
                               input_model=Input, executor=None)
    # 新内核的工具报文金标准：to_openai_tool 输出（与 tests/test_agent_loop_contract
    # 同口径）——内核注入的调用 ID 不得进模型可见 schema。
    from app.core.agent.engine import to_openai_tool

    adapter = adapt_tool(tool, AgentToolRegistry())
    assert "qianzhi_call_id" not in json.dumps(to_openai_tool(adapter))
    try:
        create_native_agent(
            AgentDefinition(), model=None, tools=[tool], checkpointer=InMemoryCheckpointStore(), revision="v1"
        )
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
