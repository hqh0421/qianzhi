"""Adapt host-owned tools to LangChain without delegating authorization to the model."""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Annotated

from langchain_core.tools import InjectedToolCallId, StructuredTool
from langgraph.runtime import get_runtime
from langgraph.types import interrupt
from pydantic import create_model

from app.core.agent.framework.contracts import AgentDefinition, AgentExecutionContext
from app.core.agent.tool_safety import requires_confirmation
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry

RESERVED = frozenset({
    "qianzhi_call_id", "workspace_id", "workspaceId", "conversation_id", "conversationId",
    "actor_user_id", "trusted_actor_id", "session", "runtime",
})


@dataclass
class HostInvocation:
    context: AgentExecutionContext
    definition: AgentDefinition
    binding: str
    thread_id: str
    model_calls: int = 0
    persistence_lease: object = None
    tool_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def check_cancelled(self):
        if self.context.abort_signal is not None and self.context.abort_signal.is_aborted:
            raise asyncio.CancelledError("Agent host cancelled this invocation")


host_invocation: ContextVar[HostInvocation | None] = ContextVar("langgraph_host_invocation", default=None)


def get_host() -> HostInvocation:
    host = host_invocation.get()
    if host is None:
        raise PermissionError("Tool execution requires an authenticated Harness invocation")
    host.check_cancelled()
    return host


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def adapt_tool(definition: AgentToolDefinition, registry: AgentToolRegistry) -> StructuredTool:
    if definition.input_schema_override is not None:
        raise ValueError("LangGraph adapter requires a typed input_model; schema overrides need explicit migration")
    for name, info in definition.input_model.model_fields.items():
        names = {item for item in (name, info.alias, info.validation_alias) if isinstance(item, str)}
        if names & RESERVED:
            raise ValueError(f"Tool schema exposes host-reserved field: {name}")
    if definition.input_model.model_config.get("extra") == "allow":
        raise ValueError("LangGraph tool inputs must not allow arbitrary extra fields")
    schema = create_model(
        f"{definition.input_model.__name__}WithCallId", __base__=definition.input_model,
        qianzhi_call_id=(Annotated[str, InjectedToolCallId], ...),
    )

    async def execute(qianzhi_call_id: Annotated[str, InjectedToolCallId], **kwargs):
        host = get_host()
        if definition.name not in host.definition.tools:
            raise PermissionError(f"Tool outside definition scope: {definition.name}")
        rules = [p.effect for p in host.definition.permissions if p.tool in (definition.name, "*")]
        if "deny" in rules:
            raise PermissionError(f"Tool denied: {definition.name}")
        if RESERVED & kwargs.keys():
            raise PermissionError("Model arguments contain host-reserved fields")
        arguments = definition.input_model.model_validate(kwargs).model_dump(mode="json")
        if "require_approval" in rules or requires_confirmation(
            definition.name, arguments, definition=definition,
        ):
            key = digest([host.thread_id, host.binding, qianzhi_call_id, definition.name, arguments])
            decision = interrupt({"kind": "qianzhi_tool_approval", "tool": definition.name,
                                  "arguments": arguments, "call_id": qianzhi_call_id, "approval_key": key})
            if not isinstance(decision, dict) or decision.get("approval_key") != key:
                raise PermissionError("Approval no longer matches the final tool call")
            if decision.get("decision") == "reject":
                return json.dumps({"ok": False, "summary": "Tool execution rejected by the user"})
            if decision.get("decision") != "approve":
                raise PermissionError("Unsupported approval decision")
        # Serialize access to the host's database session. Approval interrupts occur before this lock.
        async with host.tool_lock:
            host.check_cancelled()

            async def operation():
                context_payload = {
                    "workspace_id": host.context.workspace_id, "workspaceId": host.context.workspace_id,
                    "conversation_id": host.context.conversation_id, "conversationId": host.context.conversation_id,
                    "trusted_actor_id": host.context.actor_user_id,
                }
                if host.persistence_lease is None:
                    result = await registry.execute(
                        definition.name, arguments, session=host.context.session, runtime_context=context_payload,
                    )
                elif host.context.session_factory is None:
                    result = await registry.execute(definition.name, arguments, runtime_context=context_payload)
                else:
                    # Durable contract: every call owns a fresh session. The business transaction
                    # commits before the ledger records the result, so a recorded outcome can never be
                    # rolled back afterwards. A failed call rolls back its own flushes; the failure
                    # result itself is still recorded by the ledger.
                    async with host.context.session_factory() as session:
                        result = await registry.execute(
                            definition.name, arguments, session=session, runtime_context=context_payload,
                        )
                        if result.ok:
                            await session.commit()
                        else:
                            await session.rollback()
                return json.dumps(result.to_dict(), ensure_ascii=False)

            if host.persistence_lease is None:
                return await operation()
            info = get_runtime().execution_info
            if info is None:
                raise RuntimeError("Durable tools require native graph execution identity")
            execution_key = digest([info.checkpoint_ns, info.task_id, qianzhi_call_id])
            return await host.persistence_lease.execute_tool(
                execution_key, digest([host.binding, definition.name, arguments]), definition.name, operation,
            )

    return StructuredTool(
        name=definition.name, description=definition.description, args_schema=schema, coroutine=execute,
    )
