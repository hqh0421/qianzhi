"""Native supervisor tools backed by isolated, first-level LangGraph subagents."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Annotated, Sequence

from langchain_core.tools import InjectedToolCallId, StructuredTool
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


def build_native_subagent_specs(
    definitions: Sequence[SubAgentDefinition],
    registry: AgentToolRegistry,
) -> tuple[NativeSubAgentSpec, ...]:
    """Compile existing read-only Profile specialists without widening tool scope."""
    specs = []
    for definition in definitions:
        if definition.concurrency_mode != "read_only":
            raise ValueError(
                f"Native subagent migration is not yet enabled for side-effecting agent: {definition.name}"
            )
        tools = []
        for name in definition.tools:
            tool = registry.get(name)
            if tool is None:
                raise ValueError(f"Native subagent tool is not registered: {definition.name}.{name}")
            if tool.requires_approval:
                raise ValueError(f"Native read-only subagent contains approval tool: {definition.name}.{name}")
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
                ["qianzhi-native-subagent-v1", host.thread_id, host.run_id, qianzhi_call_id, spec.definition.name]
            ),
        )
        result = await runtime.run([{"role": "user", "content": task}], context=child_context)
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
