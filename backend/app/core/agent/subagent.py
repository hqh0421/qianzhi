"""Multi-agent architecture: sub-agent definition, registry, and execution.

对齐 Sim 的子智能体架构，采用内部进程内调度：
- 主智能体通过工具调用触发子智能体
- 子智能体有独立的 LLM 调用循环和工具集
- 结果作为 tool result 回传主智能体

参考：doc/tech/AGENT_TECH_IMPLEMENTATION.md 2.1-2.4
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.core.agent.tools.registry import AgentToolExecutionResult, AgentToolRegistry, _strip_unknown_fields
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.model import BaseSchema

logger = get_logger("agent.subagent")


# ── 子智能体定义 ─────────────────────────────────────────────────


@dataclass
class SubAgentDefinition:
    """子智能体定义。"""

    name: str  # 子智能体名称（如 "workflow"）
    description: str  # 给主智能体看的描述
    system_prompt: str  # 子智能体的系统提示
    tools: list[str]  # 子智能体可用的工具名称列表
    max_steps: int = 5  # 子智能体最大 LLM 步数


@dataclass
class SubAgentResult:
    """子智能体执行结果。"""

    ok: bool
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tokens: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


# ── 子智能体注册中心 ──────────────────────────────────────────────


class SubAgentRegistry:
    """管理所有已注册的子智能体。"""

    def __init__(self) -> None:
        self._agents: dict[str, SubAgentDefinition] = {}

    def register(self, definition: SubAgentDefinition) -> None:
        self._agents[definition.name] = definition
        logger.info("Sub-agent registered: %s (tools=%s)", definition.name, definition.tools)

    def get(self, name: str) -> SubAgentDefinition | None:
        return self._agents.get(name)

    def list(self) -> list[SubAgentDefinition]:
        return list(self._agents.values())

    def names(self) -> set[str]:
        return set(self._agents.keys())


# ── 子智能体输入 schema ──────────────────────────────────────────


class SubAgentInput(BaseSchema):
    """子智能体调用参数——主智能体传入的任务描述。"""

    task: str


# ── 子智能体执行引擎 ──────────────────────────────────────────────


ProgressCallback = Callable[[dict[str, Any]], Awaitable[None] | None]


async def _emit_progress(callback: ProgressCallback | None, event: dict[str, Any]) -> None:
    if callback is None:
        return
    result = callback(event)
    if result is not None:
        await result


async def run_subagent(
    definition: SubAgentDefinition,
    task: str,
    *,
    tool_registry: AgentToolRegistry,
    model_name: str,
    model_config: Any,
    workflow_id: str | None = None,
    session: AsyncSession | None = None,
    progress_callback: ProgressCallback | None = None,
    abort_signal: AbortSignal | None = None,
) -> SubAgentResult:
    """运行子智能体：独立 LLM 调用循环 + 工具执行。"""
    span_id = f"sub-{uuid.uuid4().hex[:12]}"
    span_start = time.time()

    logger.info(
        "Sub-agent spanStart: spanId=%s name=%s task=%s tools=%s maxSteps=%d",
        span_id,
        definition.name,
        safe_log_preview(task, 200),
        definition.tools,
        definition.max_steps,
    )
    await _emit_progress(progress_callback, {
        "type": "subagent_started",
        "spanId": span_id,
        "name": definition.name,
        "task": safe_log_preview(task, 200),
    })

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": definition.system_prompt},
        {"role": "user", "content": task},
    ]

    sub_tools = _build_subagent_tools(definition, tool_registry)

    all_tool_calls: list[dict[str, Any]] = []
    all_errors: list[str] = []
    total_tokens = {"prompt": 0, "completion": 0, "total": 0}
    last_content = ""

    for step in range(definition.max_steps):
        if abort_signal and abort_signal.is_aborted:
            logger.info("Sub-agent aborted by signal: spanId=%s", span_id)
            all_errors.append(f"任务已取消: {abort_signal.reason}")
            break

        step_start = time.time()
        content, tokens, api_tool_calls, finish_reason = await _call_subagent_model(
            messages, model_name, model_config, sub_tools
        )
        last_content = content
        for k in total_tokens:
            total_tokens[k] += tokens.get(k, 0)
        step_duration_ms = int((time.time() - step_start) * 1000)

        logger.info(
            "Sub-agent modelStep: spanId=%s step=%d/%d contentLen=%d toolCalls=%s tokens=%s durationMs=%d finishReason=%s",
            span_id,
            step + 1,
            definition.max_steps,
            len(content or ""),
            [tc.get("name") for tc in (api_tool_calls or [])],
            tokens,
            step_duration_ms,
            finish_reason or "",
        )
        await _emit_progress(progress_callback, {
            "type": "subagent_model_step",
            "spanId": span_id,
            "name": definition.name,
            "step": step + 1,
            "maxSteps": definition.max_steps,
            "toolCalls": [tc.get("name") for tc in (api_tool_calls or [])],
            "tokens": tokens,
            "finishReason": finish_reason,
            "durationMs": step_duration_ms,
        })

        if api_tool_calls:
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": content or ""}
            assistant_msg["tool_calls"] = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                    },
                }
                for tc in api_tool_calls
            ]
            messages.append(assistant_msg)

            for tc in api_tool_calls:
                # Abort 检查：子智能体每个工具执行前检测取消信号
                if abort_signal and abort_signal.is_aborted:
                    logger.info("Sub-agent tool execution aborted: spanId=%s", span_id)
                    all_errors.append(f"任务已取消: {abort_signal.reason}")
                    break
                tool_name = tc["name"]
                arguments = tc["arguments"]
                if workflow_id and "workflowId" not in arguments and "workflow_id" not in arguments:
                    arguments["workflowId"] = workflow_id

                tool_start = time.time()
                await _emit_progress(progress_callback, {
                    "type": "subagent_tool_started",
                    "spanId": span_id,
                    "name": definition.name,
                    "tool": tool_name,
                    "arguments": arguments,
                })

                result = await tool_registry.execute(tool_name, arguments, session=session)
                result_dict = result.to_dict()
                tool_duration_ms = int((time.time() - tool_start) * 1000)

                all_tool_calls.append({
                    "name": tool_name,
                    "arguments": arguments,
                    "result": result_dict,
                    "durationMs": tool_duration_ms,
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result_dict, ensure_ascii=False),
                })

                log_fn = logger.info if result.ok else logger.warning
                log_fn(
                    "Sub-agent toolDone: spanId=%s tool=%s ok=%s durationMs=%d summary=%s",
                    span_id,
                    tool_name,
                    result.ok,
                    tool_duration_ms,
                    safe_log_preview(result.summary, 200),
                )
                await _emit_progress(progress_callback, {
                    "type": "subagent_tool_completed",
                    "spanId": span_id,
                    "name": definition.name,
                    "tool": tool_name,
                    "ok": result.ok,
                    "summary": result.summary,
                    "errors": result.errors or [],
                    "durationMs": tool_duration_ms,
                })

                if not result.ok:
                    all_errors.extend(result.errors or [result.summary])
        else:
            break

    span_duration_ms = int((time.time() - span_start) * 1000)
    ok = len(all_errors) == 0

    logger.info(
        "Sub-agent spanEnd: spanId=%s name=%s ok=%s toolCalls=%d errors=%d tokens=%s durationMs=%d",
        span_id,
        definition.name,
        ok,
        len(all_tool_calls),
        len(all_errors),
        total_tokens,
        span_duration_ms,
    )
    await _emit_progress(progress_callback, {
        "type": "subagent_completed",
        "spanId": span_id,
        "name": definition.name,
        "ok": ok,
        "toolCallCount": len(all_tool_calls),
        "errorCount": len(all_errors),
        "tokens": total_tokens,
        "durationMs": span_duration_ms,
    })

    return SubAgentResult(
        ok=ok,
        content=last_content or "",
        tool_calls=all_tool_calls,
        tokens=total_tokens,
        errors=all_errors,
    )


def _build_subagent_tools(
    definition: SubAgentDefinition,
    tool_registry: AgentToolRegistry,
) -> list[dict[str, Any]]:
    """从 tool registry 中筛选子智能体可用工具，生成 OpenAI tools schema。

    使用 flatten_json_schema 递归解析 $ref/$defs，确保所有模型
    （包括弱工具调用模型）都能正确理解参数结构。
    """
    from app.core.agent.copilot_payload import flatten_json_schema

    tools = []
    for tool_name in definition.tools:
        tool_def = tool_registry.get(tool_name)
        if not tool_def:
            logger.warning("Sub-agent tool not found in registry: %s", tool_name)
            continue
        # 扁平化：解析 $ref → 内联，移除 $defs，处理 anyOf/oneOf
        schema = flatten_json_schema(tool_def.input_model.model_json_schema())
        schema.pop("title", None)
        props = dict(schema.get("properties") or {})
        req = list(schema.get("required") or [])
        # 移除运行时自动注入的字段
        for key in ("workflow_id", "workflowId", "dry_run", "dryRun"):
            props.pop(key, None)
            if key in req:
                req.remove(key)
        cleaned = {"type": "object", "properties": props}
        if req:
            cleaned["required"] = req
        tools.append({
            "type": "function",
            "function": {
                "name": tool_name,
                "description": tool_def.description,
                "parameters": cleaned,
            },
        })
    return tools


async def _call_subagent_model(
    messages: list[dict],
    model_name: str,
    model_config: Any,
    tools: list[dict] | None = None,
) -> tuple[str, dict[str, int], list[dict] | None, str | None]:
    """调用模型，返回 (content, tokens, tool_calls, finish_reason)。"""
    if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        response = await provider.chat_completion(
            model=model_name,
            messages=messages,
            temperature=model_config.temperature,
            max_tokens=model_config.max_tokens,
            tools=tools,
        )
        return response.text, {
            "prompt": response.input_tokens,
            "completion": response.output_tokens,
            "total": response.input_tokens + response.output_tokens,
        }, response.tool_calls, response.finish_reason

    provider = create_provider("mock", "local://mock", "")
    response = await provider.chat_completion(model=model_name, messages=messages)
    return response.text, {
        "prompt": response.input_tokens,
        "completion": response.output_tokens,
        "total": response.input_tokens + response.output_tokens,
    }, response.tool_calls, response.finish_reason

