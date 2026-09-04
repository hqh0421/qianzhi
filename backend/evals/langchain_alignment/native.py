"""Compare the opt-in production adapter using the same fixed upstream baseline cases."""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common import cases, observation
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel
from upstream import Cached, Context, ScriptedModel

from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_langgraph_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class Input(BaseModel):
    value: str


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
    model = ScriptedModel(case=case)
    agent = create_langgraph_agent(
        AgentDefinition(name=case["id"], tools=tuple(t.name for t in definitions),
                        permissions=permissions, max_steps=max_steps),
        model=model, tools=definitions, checkpointer=saver or InMemorySaver(), revision=revision,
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
        history = await agent.history(context=ctx)
        actual = {"answer": result.content, "has_history": len(history) > 1,
                  "has_checkpoint_ids": all(s.config["configurable"].get("checkpoint_id") for s in history)}
    else:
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
