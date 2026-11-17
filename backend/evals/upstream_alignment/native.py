"""Compare the native kernel (self-developed, zero-upstream) on the same fixed baseline cases.

Phase 5（2026-11-17）起执行内核整体自研：本适配器随之从「LangGraph 编译图 + 上游
InMemorySaver」移植到「自研循环 + 自有快照表」。两处用例意图的等价改写：

* ``checkpoint_history``：上游单轮即产生多条 checkpoint（连输入也落点）。自研内核
  按执行步落快照，单轮文本用例只有 1 条——同线程驱动两轮，验证「跨运行快照历史
  可回放且逐条可寻址」，与用例意图（历史经 checkpoint 保留）一致；
* ``has_checkpoint_ids``：自研快照的可寻址 id 是自有 ``checkpoint_id`` 列
  （``agent_graph_snapshots``），经 ``GraphRuntime.history()`` 视图暴露。

脚本模型与中间件走自研协议（``ChatModelBase`` / ``Middleware``），stimuli 仍由
``common.next_response`` 驱动——与上游侧共用同一份确定性脚本，对比才成立。
"""

import asyncio
import json
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common import cases, next_response, observation
from pydantic import BaseModel

from app.core.agent.engine import AIMessage, InMemoryCheckpointStore, Middleware, SystemMessage
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class Input(BaseModel):
    value: str


class NativeScriptedModel:
    """自研协议的脚本模型：归一化自有消息后交给公共脚本 next_response。"""

    def __init__(self, case):
        self.case = case
        self.observed = []

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, messages, **kwargs):
        normalized = []
        for message in messages:
            item = {
                "role": {"human": "user", "ai": "assistant", "tool": "tool"}.get(
                    getattr(message, "type", ""), getattr(message, "type", "")
                ),
                "content": getattr(message, "content", ""),
            }
            tool_calls = getattr(message, "tool_calls", None)
            if tool_calls:
                item["tool_calls"] = deepcopy(tool_calls)
            tool_call_id = getattr(message, "tool_call_id", None)
            if tool_call_id:
                item["tool_call_id"] = tool_call_id
            normalized.append(item)
        self.observed.append(deepcopy(normalized))
        content, calls = next_response(self.case, normalized)
        return AIMessage(
            content=content,
            tool_calls=[
                {"id": call["id"], "name": call["name"], "args": call["arguments"]} for call in calls
            ],
        )


class Context(Middleware):
    harness_layer = "context"

    async def awrap_model_call(self, request, handler):
        return await handler(request.override(
            messages=[*request.messages, SystemMessage(content="alignment-context")],
        ))


class Cached(Middleware):
    harness_layer = "context"

    async def awrap_model_call(self, request, handler):
        return AIMessage(content="cached")


def context(case_id):
    return AgentExecutionContext(workspace_id="alignment", conversation_id=case_id, actor_user_id="host-user")


def assemble(case, executions, *, saver=None, revision="baseline-v1", permissions=(), middleware=None, max_steps=10):
    async def execute(payload, session):
        executions.append(payload["value"])
        assert payload["workspace_id"] == "alignment"
        assert payload["trusted_actor_id"] == "host-user"
        return AgentToolExecutionResult(ok=True, summary=payload["value"])

    definitions = [AgentToolDefinition(
        name="custom_action", title="Action", description="Return input", category="harness",
        input_model=Input, executor=execute, defer_loading=False, requires_approval=case["kind"] == "approval",
    )] if case.get("values") else []
    stack = [Context()] if case["kind"] == "context" else [Cached()] if case["kind"] == "short_circuit" else []
    model = NativeScriptedModel(case=case)
    agent = create_native_agent(
        AgentDefinition(name=case["id"], tools=tuple(t.name for t in definitions),
                        permissions=permissions, max_steps=max_steps),
        model=model, tools=definitions, checkpointer=saver or InMemoryCheckpointStore(), revision=revision,
        middleware=stack if middleware is None else middleware,
    )
    return agent, model


async def run(case):
    if case["kind"] == "files":
        return {"id": case["id"], "status": "unsupported", "reason": "H06: Deep Agents backend adapter pending"}
    executions = []
    agent, model = assemble(case, executions)
    ctx = context(case["id"])
    result = await agent.run([{"role": "user", "content": "run alignment"}], context=ctx)
    paused = None
    if case["kind"] == "approval":
        paused = result.status == "waiting_approval" and executions == [] and len(model.observed) == 1
        result = await agent.resume({item.id: "approve" for item in result.interrupts}, context=ctx)
    if result.status != "succeeded":
        raise RuntimeError(f"Unexpected native status: {result.status}")
    if case["kind"] == "history":
        # 等价改写见模块 docstring：同线程第二轮，验证跨运行快照历史。
        second = await agent.run([{"role": "user", "content": "run alignment"}], context=ctx)
        history = await agent.history(context=ctx)
        return {"id": case["id"], "status": "observed", "observation": {
            "answer": second.content,
            "has_history": len(history) > 1,
            "has_checkpoint_ids": all(getattr(item, "checkpoint_id", None) for item in history),
        }}
    actual = observation(result.content, model.observed, executions)
    if paused is not None:
        actual["paused_before_execution"] = paused
    return {"id": case["id"], "status": "observed", "observation": actual}


async def main():
    rows = []
    for case in cases():
        try:
            rows.append(await run(case))
        except Exception as exc:
            rows.append({"id": case["id"], "status": "error", "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps({"cases": rows}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
