"""Native supervisor tools backed by isolated, first-level LangGraph subagents."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Annotated, Sequence

from langchain_core.tools import InjectedToolCallId, StructuredTool
from langgraph.types import interrupt
from pydantic import BaseModel, Field, create_model

from app.core.agent.framework.contracts import AgentDefinition
from app.core.agent.framework.langchain_tools import digest, get_host
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry


class NativeSubAgentInput(BaseModel):
    task: str = Field(min_length=1, description="Bounded task for this specialist")


@dataclass(frozen=True)
class NativeSubAgentSpec:
    definition: AgentDefinition
    description: str
    tools: tuple[AgentToolDefinition, ...]
    concurrency_mode: str


def build_native_subagent_specs(
    definitions: Sequence[SubAgentDefinition],
    registry: AgentToolRegistry,
) -> tuple[NativeSubAgentSpec, ...]:
    """Compile existing first-level Profile specialists without widening tool scope."""
    specs = []
    for definition in definitions:
        tools = []
        for name in definition.tools:
            tool = registry.get(name)
            if tool is None:
                raise ValueError(f"Native subagent tool is not registered: {definition.name}.{name}")
            tools.append(tool)
        specs.append(
            NativeSubAgentSpec(
                definition=AgentDefinition(
                    name=definition.name,
                    system_prompt=definition.system_prompt,
                    tools=tuple(definition.tools),
                    max_steps=min(definition.max_steps, 20),
                    execution_mode="react",
                ),
                description=definition.description,
                tools=tuple(tools),
                concurrency_mode=definition.concurrency_mode,
            )
        )
    return tuple(specs)


def adapt_native_subagent(spec: NativeSubAgentSpec, runtime) -> StructuredTool:
    """Expose one isolated Native subagent as a supervisor-owned tool."""
    schema = create_model(
        f"{spec.definition.name.title().replace('_', '')}TaskWithCallId",
        __base__=NativeSubAgentInput,
        qianzhi_call_id=(Annotated[str, InjectedToolCallId], ...),
    )

    async def execute(task: str, qianzhi_call_id: Annotated[str, InjectedToolCallId]):
        host = get_host()
        if spec.definition.name not in host.definition.tools:
            raise PermissionError(f"Subagent outside definition scope: {spec.definition.name}")
        child_context = replace(
            host.context,
            thread_scope_id=digest(
                ["qianzhi-native-subagent-v1", host.thread_id, qianzhi_call_id, spec.definition.name, task]
            ),
        )
        result = await runtime.current_result(context=child_context)
        if result is None:
            result = await runtime.run([{"role": "user", "content": task}], context=child_context)
        pending = result.interrupts
        if pending:
            approvals = []
            child_keys = []
            for item in pending:
                value = item.value if isinstance(getattr(item, "value", None), dict) else {}
                if value.get("kind") != "qianzhi_tool_approval" or not value.get("approval_key"):
                    raise RuntimeError("Native subagent returned unsupported interrupt")
                child_keys.append(str(value["approval_key"]))
                approvals.append(
                    {
                        "tool": str(value.get("tool") or ""),
                        "arguments": dict(value.get("arguments") or {}),
                    }
                )
            aggregate_key = digest(
                [host.thread_id, host.binding, qianzhi_call_id, spec.definition.name, task, sorted(child_keys)]
            )
            await host.emit(
                "approval",
                "required",
                "waiting_approval",
                name=spec.definition.name,
                detail={"call_id": qianzhi_call_id, "nested_count": len(approvals)},
            )
            decision = interrupt(
                {
                    "kind": "qianzhi_tool_approval",
                    "tool": spec.definition.name,
                    "arguments": {"task": task},
                    "call_id": qianzhi_call_id,
                    "approval_key": aggregate_key,
                    "nested_approvals": approvals,
                }
            )
            if not isinstance(decision, dict) or decision.get("approval_key") != aggregate_key:
                raise PermissionError("Subagent approval no longer matches the pending child calls")
            child_decision = str(decision.get("decision") or "")
            if child_decision not in {"approve", "reject"}:
                raise PermissionError("Unsupported subagent approval decision")
            feedback = str(decision.get("feedback") or "")
            result = await runtime.resume(
                {
                    item.id: {
                        "decision": child_decision,
                        "feedback": feedback,
                    }
                    for item in pending
                },
                context=child_context,
            )
        if result is None:
            raise RuntimeError("Native subagent did not produce a result")
        if result.status != "succeeded":
            raise RuntimeError(f"Native subagent returned unsupported status: {result.status}")
        return json.dumps(
            {"ok": True, "summary": result.content, "subagent": spec.definition.name},
            ensure_ascii=False,
        )

    return StructuredTool(
        name=spec.definition.name,
        description=spec.description,
        args_schema=schema,
        coroutine=execute,
    )
