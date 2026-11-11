"""Adapt host-owned tools to chat models without delegating authorization to the model."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Annotated, Any

from langchain_core.tools import InjectedToolCallId, StructuredTool
from langgraph.runtime import get_runtime
from langgraph.types import interrupt
from pydantic import BaseModel, Field, create_model

from app.core.agent.abort import AbortError
from app.core.agent.framework.contracts import AgentDefinition, AgentExecutionContext, NativeAgentEvent
from app.core.agent.tool_safety import requires_confirmation
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry

RESERVED = frozenset(
    {
        "qianzhi_call_id",
        "workspace_id",
        "workspaceId",
        "conversation_id",
        "conversationId",
        "actor_user_id",
        "trusted_actor_id",
        "session",
        "runtime",
    }
)


@dataclass
class HostInvocation:
    context: AgentExecutionContext
    definition: AgentDefinition
    binding: str
    thread_id: str
    model_calls: int = 0
    persistence_lease: object = None
    tool_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    run_id: str = ""
    events: list[NativeAgentEvent] = field(default_factory=list)
    # 本次运行的模型调用数。`model_calls` 是跨轮累计值（持久化到 checkpoint，
    # 用于展示与配额），但预算必须按单次运行判定：按累计值算会让长会话在第 N 轮
    # 永久撞墙——用户每轮都在场，新一轮理应重新拿到完整预算。
    run_model_calls: int = 0
    # 由 Harness 装配时注入；为空则按 definition 的步数上限现场推导。
    step_budget: object = None
    budget_nudged: bool = False
    # 结束原因的机读标记。预算耗尽不是失败（已完成的工作有效），但也绝不能
    # 当成正常完成——子代理要据此告诉父代理「没干完、可以续」。
    stop_reason: str = ""

    def check_cancelled(self):
        if self.context.abort_signal is not None and self.context.abort_signal.is_aborted:
            raise AbortError(
                reason=getattr(self.context.abort_signal, "reason", "") or "cancelled",
                context="native_host",
            )

    async def emit(self, event_type, phase, status, *, name=None, detail=None):
        event = NativeAgentEvent(
            type=event_type,
            phase=phase,
            status=status,
            run_id=self.run_id,
            sequence=len(self.events) + 1,
            name=name,
            detail=detail or {},
        )
        self.events.append(event)
        if self.context.event_store is not None:
            await self.context.event_store.append(event, context=self.context, thread_id=self.thread_id)
        callback = self.context.progress_callback
        if callback is not None:
            result = callback(event.model_dump())
            if inspect.isawaitable(result):
                await result


host_invocation: ContextVar[HostInvocation | None] = ContextVar("host_tool_invocation", default=None)


class HostStructuredTool(StructuredTool):
    """StructuredTool that can expose an exact host-owned JSON Schema."""

    model_schema_override: dict[str, Any] | None = Field(default=None, exclude=True)

    @property
    def tool_call_schema(self):
        if self.model_schema_override is None:
            return super().tool_call_schema
        return {**deepcopy(self.model_schema_override), "description": self.description}


def get_host() -> HostInvocation:
    host = host_invocation.get()
    if host is None:
        raise PermissionError("Tool execution requires an authenticated Harness invocation")
    host.check_cancelled()
    return host


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def adapt_tool(definition: AgentToolDefinition, registry: AgentToolRegistry) -> StructuredTool:
    model_schema_override = None
    input_model = definition.input_model
    if definition.input_schema_override is not None:
        model_schema_override = deepcopy(definition.input_schema_override)
        if model_schema_override.get("type", "object") != "object" or not isinstance(
            model_schema_override.get("properties", {}), dict
        ):
            raise ValueError("Tool schema override must describe an object")
        reserved_properties = RESERVED & set(model_schema_override.get("properties", {}))
        if reserved_properties:
            raise ValueError(f"Tool schema exposes host-reserved fields: {sorted(reserved_properties)}")
        if model_schema_override.get("additionalProperties") is True:
            raise ValueError("Tool schema override must not allow arbitrary extra fields")
        input_model = type(
            f"{definition.input_model.__name__}NativeSafe",
            (definition.input_model,),
            {"model_config": {**definition.input_model.model_config, "extra": "forbid"}},
        )
    reserved_in_model = {
        name
        for name, info in definition.input_model.model_fields.items()
        if {item for item in (name, info.alias, info.validation_alias) if isinstance(item, str)} & RESERVED
    }
    input_model = definition.input_model
    if reserved_in_model:
        # 宿主保留字段（workspace_id 等）由 registry.execute 在 Pydantic 校验之后以可信
        # runtime_context 注入并覆盖（见其 docstring：敏感内部字段不得暴露进模型 schema），
        # 且模型伪造值会在执行入口被 PermissionError 拒绝。遗留的内置工具入参模型仍把
        # workspace_id（含必填形态）声明在入参里；Native 链上注入是无条件的，把保留字段
        # 从模型可见入参中剥离即可，而不是让整轮对话失败。注意：create_model 重建不携带
        # 类级校验器——受影响工具的执行器自身保留了入参校验。
        input_model = create_model(
            f"{definition.input_model.__name__}NativeStripped",
            __base__=BaseModel,
            **{
                name: (info.annotation, info)
                for name, info in definition.input_model.model_fields.items()
                if name not in reserved_in_model
            },
        )
    if definition.input_schema_override is None and input_model.model_config.get("extra") == "allow":
        raise ValueError("Tool inputs must not allow arbitrary extra fields")
    args_schema = create_model(
        f"{definition.input_model.__name__}WithCallId",
        __base__=input_model,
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
            definition.name,
            arguments,
            definition=definition,
        ):
            key = digest([host.thread_id, host.binding, qianzhi_call_id, definition.name, arguments])
            await host.emit(
                "approval",
                "required",
                "waiting_approval",
                name=definition.name,
                detail={"call_id": qianzhi_call_id},
            )
            decision = interrupt(
                {
                    "kind": "qianzhi_tool_approval",
                    "tool": definition.name,
                    "arguments": arguments,
                    "call_id": qianzhi_call_id,
                    "approval_key": key,
                }
            )
            if not isinstance(decision, dict) or decision.get("approval_key") != key:
                raise PermissionError("Approval no longer matches the final tool call")
            if decision.get("decision") == "reject":
                feedback = str(decision.get("feedback") or "").strip()
                summary = "Tool execution rejected by the user"
                if feedback:
                    summary += f": {feedback[:500]}"
                return json.dumps({"ok": False, "summary": summary})
            if decision.get("decision") != "approve":
                raise PermissionError("Unsupported approval decision")
        # Serialize access to the host's database session. Approval interrupts occur before this lock.
        async with host.tool_lock:
            host.check_cancelled()

            async def operation():
                await host.emit("tool", "started", "running", name=definition.name, detail={"call_id": qianzhi_call_id})
                context_payload = {
                    "workspace_id": host.context.workspace_id,
                    "workspaceId": host.context.workspace_id,
                    "conversation_id": host.context.conversation_id,
                    "conversationId": host.context.conversation_id,
                    "trusted_actor_id": host.context.actor_user_id,
                }
                if host.persistence_lease is None:
                    result = await registry.execute(
                        definition.name,
                        arguments,
                        session=host.context.session,
                        runtime_context=context_payload,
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
                            definition.name,
                            arguments,
                            session=session,
                            runtime_context=context_payload,
                        )
                        if result.ok:
                            await session.commit()
                        else:
                            await session.rollback()
                await host.emit(
                    "tool",
                    "completed",
                    "succeeded" if result.ok else "failed",
                    name=definition.name,
                    detail={"call_id": qianzhi_call_id, "ok": result.ok},
                )
                return json.dumps(result.to_dict(), ensure_ascii=False)

            if host.persistence_lease is None:
                return await operation()
            info = get_runtime().execution_info
            if info is None:
                raise RuntimeError("Durable tools require native graph execution identity")
            execution_key = digest([info.checkpoint_ns, info.task_id, qianzhi_call_id])
            return await host.persistence_lease.execute_tool(
                execution_key,
                digest([host.binding, definition.name, arguments]),
                definition.name,
                operation,
            )

    return HostStructuredTool(
        name=definition.name,
        description=definition.description,
        args_schema=args_schema,
        coroutine=execute,
        model_schema_override=model_schema_override,
    )
