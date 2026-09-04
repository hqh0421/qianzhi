"""Request-local lifecycle driver; no second model/tool execution engine."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
from functools import wraps
from typing import Any
from uuid import uuid4

from app.core.agent.framework.contracts import AgentEvent, AgentPermission
from app.core.agent.framework.middleware import AgentMiddleware


async def emit_lifecycle(callback, scope, phase, status):
    if callback is None:
        return
    event = AgentEvent(
        run_id=scope.context["run_id"], parent_run_id=scope.context.get("parent_run_id"),
        agent_name=scope.context.get("agent_name"), phase=phase, status=status,
    )
    value = callback(event.model_dump())
    if inspect.isawaitable(value):
        await value


@dataclass
class AgentLifecycle:
    middleware: tuple[AgentMiddleware, ...]
    permissions: tuple[Any, ...]
    context: dict[str, Any]
    fingerprint: str
    state: dict[str, Any] = field(default_factory=lambda: {"messages": [], "step": 0, "tools": [], "extra": {}})

    async def before(self, messages: list[dict]) -> list[dict]:
        self.state["messages"] = deepcopy(messages)
        for mw in self.middleware:
            self.state = await mw.before_agent(deepcopy(self.context), deepcopy(self.state))
            if not isinstance(self.state, dict) or not isinstance(self.state.get("messages"), list):
                raise ValueError("before_agent must return state with messages")
        self.checkpoint()
        return deepcopy(self.state["messages"])

    def checkpoint(self) -> dict:
        # Fail on non-serializable state instead of silently losing recovery data.
        return json.loads(json.dumps({"version": 1, "fingerprint": self.fingerprint, "extra": self.state["extra"]}))

    def restore(self, checkpoint: dict | None) -> None:
        if checkpoint is None:
            if self.middleware or self.permissions:
                raise ValueError(
                    "Legacy checkpoint has no Harness configuration; resume with the original configuration"
                )
            return
        if checkpoint.get("version") != 1 or checkpoint.get("fingerprint") != self.fingerprint:
            raise ValueError("Harness configuration differs from the saved run")
        self.state["extra"] = deepcopy(checkpoint.get("extra", {}))

    def check_tool(self, name: str) -> None:
        if any(p.effect == "deny" and p.tool in (name, "*") for p in self.permissions):
            raise PermissionError(f"Tool denied by Agent policy: {name}")

    def needs_approval(self, name: str) -> bool:
        self.check_tool(name)
        return any(p.effect == "require_approval" and p.tool in (name, "*") for p in self.permissions)


active_lifecycle: ContextVar[AgentLifecycle | None] = ContextVar("agent_lifecycle", default=None)


async def finish_lifecycle(scope, callback, terminal, failure, result):
    """Run every finalizer; cleanup cannot replace the original failure."""
    cleanup_failure = None
    for mw in reversed(scope.middleware):
        try:
            updated = await mw.after_agent(
                deepcopy(scope.context), deepcopy(scope.state), deepcopy(terminal),
            )
            if result is not None and isinstance(updated, dict):
                result.content = str(updated.get("content", result.content))
                terminal["content"] = result.content
        except BaseException as exc:
            if cleanup_failure is None:
                cleanup_failure = exc
            if failure is None:
                terminal["status"] = "aborted" if isinstance(exc, asyncio.CancelledError) else "failed"
    try:
        await emit_lifecycle(callback, scope, "finished", terminal["status"])
    except BaseException as exc:
        if cleanup_failure is None:
            cleanup_failure = exc
    if failure is None and cleanup_failure is not None:
        raise cleanup_failure


def runtime_lifecycle(run):
    """Wrap all terminal paths, including approval returns and raised errors."""
    @wraps(run)
    async def wrapped(self, request, **kwargs):
        middleware = tuple(kwargs.pop("middleware", ()))
        permissions = tuple(AgentPermission.model_validate(p) for p in kwargs.pop("permissions", ()))
        definition_key = kwargs.pop("definition_key", "")
        fingerprint = hashlib.sha256(json.dumps({
            "definition": definition_key,
            "tools": [
                (t.name, t.requires_approval, t.input_schema_override or t.input_model.model_json_schema())
                for t in kwargs.get("extra_tools") or ()
            ],
            "middleware": [
                f"{type(m).__module__}.{type(m).__qualname__}:{m.name}:{getattr(m, 'configuration_key', '')}"
                for m in middleware
            ],
            "permissions": [p.model_dump() for p in permissions],
        }, sort_keys=True).encode()).hexdigest()
        scope = AgentLifecycle(middleware, permissions, {
            "run_id": uuid4().hex,
            "workspace_id": request.workspace_id,
            "conversation_id": request.conversation_id,
            "actor_user_id": kwargs.get("trusted_actor_id"),
            "resuming": bool(kwargs.get("resume_state_id") or kwargs.get("approval_state_id")),
        }, fingerprint)
        token = active_lifecycle.set(scope)
        result = None
        failure = None
        try:
            await emit_lifecycle(kwargs.get("progress_callback"), scope, "started", "running")
            result = await run(self, request, **kwargs)
            return result
        except BaseException as exc:
            failure = exc
            raise
        finally:
            try:
                terminal = result.model_dump(by_alias=True) if result is not None else {
                    "status": "aborted" if isinstance(failure, asyncio.CancelledError) else "failed",
                    "errors": [type(failure).__name__],
                }
                await finish_lifecycle(scope, kwargs.get("progress_callback"), terminal, failure, result)
            finally:
                active_lifecycle.reset(token)
    return wrapped


def subagent_lifecycle(run):
    @wraps(run)
    async def wrapped(definition, task, **kwargs):
        parent = active_lifecycle.get()
        if parent is None:
            return await run(definition, task, **kwargs)
        child = AgentLifecycle(parent.middleware, parent.permissions, {
            **parent.context, "run_id": uuid4().hex, "parent_run_id": parent.context["run_id"],
            "agent_name": definition.name, "resuming": bool(kwargs.get("resume_snapshot")),
        }, parent.fingerprint + ":" + definition.name)
        snapshot = kwargs.get("resume_snapshot")
        if snapshot:
            child.restore(snapshot.get("agentLifecycle"))
        token = active_lifecycle.set(child)
        result = None
        failure = None
        try:
            await emit_lifecycle(kwargs.get("progress_callback"), child, "started", "running")
            result = await run(definition, task, **kwargs)
            if result.resume_snapshot is not None:
                result.resume_snapshot["agentLifecycle"] = child.checkpoint()
            return result
        except BaseException as exc:
            failure = exc
            raise
        finally:
            try:
                status = (
                    "waiting_approval" if result and result.approval_required else
                    "completed" if result and result.ok else
                    "aborted" if isinstance(failure, asyncio.CancelledError) else "failed"
                )
                await finish_lifecycle(child, kwargs.get("progress_callback"), {
                    "status": status, "content": result.content if result else "",
                }, failure, result)
            finally:
                active_lifecycle.reset(token)
    return wrapped


async def model_request(messages: list[dict], tools: list[dict] | None) -> tuple[list[dict], list[dict] | None]:
    scope = active_lifecycle.get()
    if not scope or not scope.middleware:
        return messages, tools
    payload = {"messages": deepcopy(messages), "tools": deepcopy(tools)}
    allowed = {t["function"]["name"]: t for t in tools or []}
    for mw in scope.middleware:
        payload = await mw.on_model_request(deepcopy(scope.context), payload)
    if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
        raise ValueError("model request hook must return messages")
    for tool in payload.get("tools") or []:
        if allowed.get(tool["function"]["name"]) != tool:
            raise PermissionError("Middleware cannot add or modify authorized tool schemas")
    scope.state["messages"] = deepcopy(payload["messages"])
    scope.state["step"] += 1
    return payload["messages"], payload.get("tools")


async def model_response(content, tokens, tool_calls, finish_reason):
    scope = active_lifecycle.get()
    payload = {"content": content, "tokens": tokens, "tool_calls": tool_calls, "finish_reason": finish_reason}
    if scope:
        for mw in reversed(scope.middleware):
            payload = await mw.on_model_response(deepcopy(scope.context), deepcopy(payload))
    # Token accounting and raw calls belong to Runtime; response hooks may edit text only.
    return payload["content"], tokens, tool_calls, finish_reason
