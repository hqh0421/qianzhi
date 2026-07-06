"""Agent runtime schemas."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.model import BaseSchema


class AgentRuntimeMessage(BaseSchema):
    role: str = Field(pattern="^(system|user|assistant|tool)$")
    content: str = ""


class AgentRuntimeToolConfig(BaseSchema):
    name: str
    params: dict[str, Any] = Field(default_factory=dict)
    usage_control: str = Field(default="auto", alias="usageControl")


class AgentRuntimeRunRequest(BaseSchema):
    messages: list[AgentRuntimeMessage] = Field(default_factory=list)
    tools: list[AgentRuntimeToolConfig] = Field(default_factory=list)
    workflow_id: str | None = Field(default=None, alias="workflowId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    model: str | None = None
    max_steps: int = Field(default=5, alias="maxSteps", ge=0, le=20)
    dry_run: bool = Field(default=False, alias="dryRun")
    max_parallel_tools: int = Field(
        default=3,
        alias="maxParallelTools",
        ge=1,
        le=10,
        description="Maximum number of tools to execute in parallel (1 = sequential)",
    )
    response_format: dict[str, Any] | None = Field(default=None, alias="responseFormat")
    reasoning_effort: str | None = Field(default=None, alias="reasoningEffort")
    verbosity: str | None = None
    thinking_level: str | None = Field(default=None, alias="thinkingLevel")
    previous_interaction_id: str | None = Field(default=None, alias="previousInteractionId")
    temperature: float | None = None
    memory_type: str | None = Field(default=None, alias="memoryType")
    sliding_window_size: int | None = Field(default=None, alias="slidingWindowSize")
    sliding_window_tokens: int | None = Field(default=None, alias="slidingWindowTokens")
    execution_mode: str = Field(
        default="function_calling",
        alias="executionMode",
        description="Agent 执行模式: function_calling / react / plan_and_execute / single_turn",
    )


class AgentRuntimeToolCall(BaseSchema):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)


class AgentRuntimeRunResponse(BaseSchema):
    content: str
    status: str
    model: str
    tokens: dict[str, int]
    tool_calls: list[AgentRuntimeToolCall] = Field(default_factory=list, alias="toolCalls")
    structured: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
