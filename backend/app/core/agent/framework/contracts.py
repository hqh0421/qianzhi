"""Serializable configuration and trusted, request-scoped execution context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AgentPermission(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tool: str = Field(min_length=1)
    effect: Literal["deny", "require_approval"]


class AgentDefinition(BaseModel):
    """Internal SDK v1; executable code and secrets are supplied by the host."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    name: str = Field(default="harness-agent", min_length=1)
    model: str | None = None
    system_prompt: str = ""
    tools: tuple[str, ...] = ()
    max_steps: int = Field(default=10, ge=1, le=20)
    execution_mode: Literal["react", "function_calling", "single_turn", "plan_and_execute"] = "react"
    permissions: tuple[AgentPermission, ...] = ()

    @model_validator(mode="after")
    def unique_tools(self) -> AgentDefinition:
        if len(set(self.tools)) != len(self.tools):
            raise ValueError("AgentDefinition contains duplicate tool references")
        return self


@dataclass(frozen=True)
class AgentExecutionContext:
    """Only the authenticated host constructs this context; never model input.

    ``session`` is the legacy shared-session contract: the host endpoint owns the
    commit boundary. ``session_factory`` is the durable contract: a callable
    returning an async context manager that yields a fresh session per tool call;
    the tool adapter commits a successful call's business transaction before the
    execution ledger records its result.
    """

    workspace_id: str | None = None
    conversation_id: str | None = None
    thread_scope_id: str | None = None
    actor_user_id: str | None = None
    session: Any = None
    session_factory: Any = None
    model_config: Any = None
    progress_callback: Any = None
    abort_signal: Any = None
    event_store: Any = None
    # 委派方预测的子代理模型步数预算（原生子代理专用）。None 表示使用 definition
    # 的默认预算；有值时只能收紧默认预算，收紧语义单点收口在
    # graph_runtime._resolve_step_budget，任何调用方都放大不了。
    step_budget_override: int | None = None


class AgentEvent(BaseModel):
    """Envelope for lifecycle events; existing detailed Runtime events remain compatible."""

    type: Literal["agent_lifecycle"] = "agent_lifecycle"
    run_id: str
    parent_run_id: str | None = None
    phase: Literal["started", "finished"]
    status: str
    agent_name: str | None = None


class NativeAgentEvent(BaseModel):
    """Stable platform envelope emitted by the native agent runtime."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["run", "model", "tool", "approval"]
    phase: Literal["started", "completed", "required"]
    status: Literal["running", "succeeded", "failed", "aborted", "waiting_approval"]
    run_id: str
    sequence: int = Field(ge=1)
    name: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
