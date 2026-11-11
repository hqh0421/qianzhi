"""Run the real Qianzhi Harness/Runtime; only model and persistence boundaries are fake."""

import asyncio
import json
import sys
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common import cases, next_response, observation
from pydantic import BaseModel

from app.core.agent.framework import AgentExecutionContext, AgentMiddleware
from app.core.agent.framework.lifecycle import active_lifecycle
from app.core.agent.harness import create_agent
from app.core.agent.model_policy import ResolvedRoleModel
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry


class Input(BaseModel):
    value: str


class Context(AgentMiddleware):
    async def on_model_request(self, context, request):
        request["messages"].append({"role": "system", "content": "alignment-context"})
        return request


def memory_host(stack):
    """Scope fake storage to one case; this does not certify durability."""
    states = {}

    async def registry(**kwargs):
        return AgentToolRegistry()

    async def policy(*args):
        return {}

    async def role(session, workspace, name, config):
        return ResolvedRoleModel(config, True, name)

    async def save(session, **kwargs):
        key = kwargs.pop("state_id", f"state-{len(states)}")
        value = deepcopy(kwargs)
        value["extra"]["agentLifecycle"] = active_lifecycle.get().checkpoint()
        states[key] = SimpleNamespace(id=key, **value)
        return {"id": key}

    async def update(session, state_id, **kwargs):
        if "extra" in kwargs:
            kwargs["extra"]["agentLifecycle"] = active_lifecycle.get().checkpoint()
        for key, value in deepcopy(kwargs).items():
            setattr(states[state_id], key, value)

    async def get(session, state_id, **kwargs):
        return states.get(state_id)

    async def cleanup(*args, **kwargs):
        return 0

    for name, replacement in {"load_agent_tool_registry": registry, "load_agent_model_policy": policy,
                              "resolve_role_model": role}.items():
        stack.enter_context(patch("app.core.agent.runtime." + name, replacement))
    for name, replacement in {"save_runtime_state": save, "update_runtime_state": update,
                              "get_runtime_state": get, "cleanup_old_states": cleanup}.items():
        stack.enter_context(patch("app.services.agent_runtime_state_service." + name, replacement))


async def run(case):
    gaps = {
        "short_circuit": "F04: no wrap-model handler or short-circuit protocol",
        "history": "R07: no checkpoint history API",
        "files": "H06: no compatible state filesystem backend",
    }
    if case["kind"] in gaps:
        return {"id": case["id"], "status": "unsupported", "reason": gaps[case["kind"]]}
    observed, executions = [], []

    async def executor(payload, session):
        executions.append(payload["value"])
        return AgentToolExecutionResult(ok=True, summary=payload["value"])

    async def model(messages, *args, **kwargs):
        observed.append(deepcopy(messages))
        content, calls = next_response(case, messages)
        return content, {}, calls, "tool_calls" if calls else "stop"

    definitions = [AgentToolDefinition(
        name="custom_action", title="Action", description="Echo input", category="harness",
        input_model=Input, executor=executor, defer_loading=False,
        requires_approval=case["kind"] == "approval",
    )] if case.get("values") else []
    agent = create_agent(tools=definitions, middleware=[Context()] if case["kind"] == "context" else [])
    agent.runtime._call_model_streaming = model
    agent.runtime._call_model = model
    with ExitStack() as stack:
        memory_host(stack)
        context = AgentExecutionContext(workspace_id="alignment", conversation_id=case["id"], session=object())
        result = await agent.run([{"role": "user", "content": "run alignment"}], context=context)
        paused = None
        if case["kind"] == "approval":
            paused = result.status == "waiting_approval" and executions == [] and len(observed) == 1
            approval = result.structured["approvalRequests"][0]
            result = await agent.run([], context=context, approval_state_id=result.structured["approvalId"],
                                     approved_tool_call_keys=set(approval["approvalKeys"]))
        if result.status != "succeeded":
            raise RuntimeError(f"Unexpected terminal status: {result.status}")
    actual = observation(result.content, observed, executions)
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
