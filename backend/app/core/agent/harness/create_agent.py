"""Harness assembles capabilities; AgentRuntime owns every execution."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.core.agent.framework import AgentDefinition, AgentExecutionContext, AgentPermission
from app.core.agent.harness.backends import MockBackend
from app.core.agent.harness.backends.protocol import BackendProtocol
from app.core.agent.harness.middleware import AgentMiddleware, MockBackendMiddleware
from app.core.agent.harness.subagent_spec import SubAgentSpec
from app.core.agent.tools.registry import AgentToolDefinition
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeToolConfig


def create_agent(
    model: str | None = None,
    tools: Sequence[AgentToolDefinition | dict] | None = None,
    *,
    system_prompt: str | None = None,
    tool_refs: Sequence[str] = (),
    middleware: Sequence[AgentMiddleware] = (),
    subagents: Sequence[SubAgentSpec | dict] | None = None,
    skills: list[str] | None = None,
    memory: list[str] | None = None,
    permissions: list[dict[str, Any]] | None = None,
    backend: BackendProtocol | None = None,
    auto_reset_backend: bool = True,
    interrupt_on: dict[str, bool] | None = None,
    state_schema: type | None = None,
    scenario: str | None = None,
    max_steps: int = 10,
    execution_mode: str = "react",
    name: str | None = None,
) -> HarnessAgent:
    from app.core.agent.subagent import SubAgentDefinition

    if state_schema is not None:
        raise ValueError("Custom state_schema is unsupported; use middleware state.extra")
    if skills or memory:
        raise ValueError("Path-based skills/memory require a content backend; use ContextMiddleware")
    normalized_permissions = []
    for raw in permissions or ():
        rule = dict(raw)
        if "mode" in rule:
            if rule.pop("mode") != "interrupt":
                raise ValueError("Only legacy mode=interrupt is supported")
            rule["effect"] = "require_approval"
        normalized_permissions.append(AgentPermission.model_validate(rule))
    for tool, enabled in (interrupt_on or {}).items():
        if enabled:
            normalized_permissions.append(AgentPermission(tool=tool, effect="require_approval"))
    if backend is None and scenario:
        backend = MockBackend(scenario=scenario)
    stack = list(middleware)
    if backend is not None:
        stack.insert(0, MockBackendMiddleware(backend, auto_reset=auto_reset_backend))
    extra_tools = [tool for mw in stack for tool in (mw.tools or [])] + list(tools or [])
    if any(not isinstance(tool, AgentToolDefinition) for tool in extra_tools):
        raise TypeError("tools must contain AgentToolDefinition instances")
    compiled_subagents = []
    for spec in subagents or ():
        data = dict(spec)
        unsupported = set(data) - {"name", "description", "system_prompt", "tools", "max_steps"}
        if unsupported:
            raise ValueError(f"Unsupported subagent fields: {sorted(unsupported)}")
        child_tools = []
        for tool in data.get("tools", []):
            if isinstance(tool, AgentToolDefinition):
                if not any(item is tool for item in extra_tools):
                    extra_tools.append(tool)
                child_tools.append(tool.name)
            elif isinstance(tool, str):
                child_tools.append(tool)
            else:
                raise TypeError("Unsupported subagent tool reference")
        compiled_subagents.append(SubAgentDefinition(
            name=data["name"], description=data["description"], system_prompt=data["system_prompt"],
            tools=child_tools, max_steps=data.get("max_steps", 5),
        ))
    names = [tool.name for tool in extra_tools] + [sub.name for sub in compiled_subagents] + list(tool_refs)
    if len(names) != len(set(names)):
        raise ValueError("Duplicate tool/subagent name")
    definition = AgentDefinition(
        name=name or "harness-agent", model=model, system_prompt=system_prompt or "",
        tools=tuple(names), max_steps=max_steps, execution_mode=execution_mode,
        permissions=tuple(normalized_permissions),
    )
    return HarnessAgent(definition, extra_tools, compiled_subagents, stack, backend)


class HarnessAgent:
    def __init__(self, definition, tools, subagents, middleware, backend=None):
        from app.core.agent.runtime import AgentRuntime

        self.definition = definition
        self.name = definition.name
        self.model = definition.model
        self.system_prompt = definition.system_prompt
        self.max_steps = definition.max_steps
        self.execution_mode = definition.execution_mode
        self.tools = tools
        self.subagents = subagents
        self.middleware = middleware
        self.backend = backend
        self.runtime = AgentRuntime()

    async def run(
        self,
        messages: Sequence[dict[str, Any] | AgentRuntimeMessage],
        *,
        context: AgentExecutionContext | None = None,
        model_config=None,
        session=None,
        progress_callback=None,
        abort_signal=None,
        **kwargs,
    ):
        if context:
            model_config = context.model_config
            session = context.session
            progress_callback = context.progress_callback
            abort_signal = context.abort_signal
            kwargs["trusted_actor_id"] = context.actor_user_id
        workspace_id = kwargs.pop("workspace_id", None)
        conversation_id = kwargs.pop("conversation_id", None)
        if context:
            workspace_id = context.workspace_id
            conversation_id = context.conversation_id
        normalized = [
            m if isinstance(m, AgentRuntimeMessage) else AgentRuntimeMessage.model_validate(m) for m in messages
        ]
        if self.system_prompt:
            normalized.insert(0, AgentRuntimeMessage(role="system", content=self.system_prompt))
        request = AgentRuntimeRunRequest(
            messages=normalized, model=self.model, max_steps=self.max_steps, execution_mode=self.execution_mode,
            tools=[AgentRuntimeToolConfig(name=name) for name in self.definition.tools],
            workspace_id=workspace_id, conversation_id=conversation_id,
            approval_mode=kwargs.pop("approval_mode", "risk_only"),
            approved_tool_call_keys=kwargs.pop("approved_tool_call_keys", set()),
            approval_decision=kwargs.pop("approval_decision", None),
            approval_feedback=kwargs.pop("approval_feedback", None),
        )
        return await self.runtime.run(
            request, model_config=model_config, session=session, progress_callback=progress_callback,
            abort_signal=abort_signal, extra_tools=self.tools, extra_subagents=self.subagents,
            middleware=self.middleware, permissions=self.definition.permissions,
            definition_key=self.definition.model_dump_json() + repr([
                (sub.name, sub.description, sub.system_prompt, sub.tools, sub.max_steps) for sub in self.subagents
            ]),
            strict_tool_scope=True, **kwargs,
        )


def create_agent_from_definition(
    definition: AgentDefinition,
    *,
    tools: Sequence[AgentToolDefinition],
    middleware: Sequence[AgentMiddleware] = (),
) -> HarnessAgent:
    """Resolve a versioned definition against host-owned tool implementations."""
    available = {tool.name: tool for tool in tools}
    if len(available) != len(tools):
        raise ValueError("Duplicate host tool definitions")
    missing = set(definition.tools) - available.keys()
    if missing:
        raise ValueError(f"Unresolved tool references: {sorted(missing)}")
    return create_agent(
        name=definition.name, model=definition.model, system_prompt=definition.system_prompt,
        tools=[available[name] for name in definition.tools], middleware=middleware,
        max_steps=definition.max_steps, execution_mode=definition.execution_mode,
        permissions=[p.model_dump() for p in definition.permissions],
    )
