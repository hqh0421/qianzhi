"""Multi-agent architecture: sub-agent definition, registry, and execution.

对齐 Sim 的子智能体架构，采用内部进程内调度：
- 主智能体通过工具调用触发子智能体
- 子智能体有独立的 LLM 调用循环和工具集
- 结果作为 tool result 回传主智能体

参考：doc/tech/AGENT_TECH_IMPLEMENTATION.md 2.1-2.4
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Awaitable, Callable, Literal
from zoneinfo import ZoneInfo

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.agent.abort import AbortError, AbortSignal, await_with_abort
from app.core.agent.db_transaction import release_transaction_before_external_wait
from app.core.agent.framework.lifecycle import active_lifecycle, model_request, model_response, subagent_lifecycle
from app.core.agent.plan_runtime import (
    PlanRuntimeState,
    compact_plan_execution_messages,
    create_default_plan_verifier_registry,
    judge_plan_completion,
    render_plan_ledger,
)
from app.core.agent.prompt_policies import (
    append_subagent_clarification_protocol,
    is_subagent_clarification_request,
)
from app.core.agent.subagent_strategy import (
    build_subagent_planner_messages,
    parse_subagent_plan,
    render_current_plan_step,
    render_subagent_execution_plan,
    resolve_subagent_execution_strategy,
)
from app.core.agent.subagent_tooling import (
    SUBAGENT_DISCOVERY_TOOL_NAMES,
    build_subagent_discovery_tools,
    build_subagent_loaded_tool_schema,
    load_subagent_tool_detail,
    search_subagent_tools,
)
from app.core.agent.tool_safety import approval_key, requires_confirmation
from app.core.agent.tools.registry import AgentToolExecutionResult, AgentToolRegistry
from app.core.model.openai_provider import create_provider
from app.core.model.provider import resolve_thinking_level
from app.core.nodes import create_default_node_registry
from app.core.workflow.lint import lint_workflow
from app.core.workflow.planner import GraphPlanner, WorkflowValidationError
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.model import BaseSchema
from app.services import workflow_service

logger = get_logger("agent.subagent")
WORKFLOW_FINAL_VALIDATION_ERROR_PREFIX = "workflow_final_validation:"

_NON_FATAL_REACT_TOOLS = {
    "get_block_type_metadata",
    "search_nodes",
    "get_workflow",
    "list_nodes",
    "get_node_upstream_references",
    "get_workflow_run_options",
    # edit_workflow diagnostics must be returned to the ReAct loop so the
    # workflow sub-agent can correct and retry instead of failing the task.
    "edit_workflow",
    # Open-web research is opportunistic: one blocked, rate-limited or
    # unreachable source is an observation, not a failed research task. The
    # research agent should disclose the gap and continue with other sources.
    "web_search",
    "web_fetch",
    "web_retrieve",
    "web_site_search",
    "browser_network_discover",
    "web_api_fetch",
    "browser_workflow_run",
    "browser_use_extract",
    "browser_use_run_task",
    "browser_use_screenshot",
}

SUBAGENT_TOOL_CALL_LIMITS = {
    # Bound stateful workflow repairs to prevent model retry loops.
    "edit_workflow": 8,
    "web_search": 15,
    "web_fetch": 12,
    "browser_network_discover": 3,
    "web_api_fetch": 12,
    "web_site_search": 12,
    "web_retrieve": 8,
    "browser_workflow_run": 3,
    # A browser task may need one observation and a bounded correction, but
    # must never consume an entire long-running agent turn.
    "run_browser_task": 6,
}
_CONSECUTIVE_FAILURE_LIMITS = {"run_browser_task": 2}
# plan_and_execute 模式下，模型无工具调用却被"计划未完成"顶回去的次数上限。
# 超过后接受模型的收敛结论：反复顶回只会烧掉步数预算（日志中见过连顶 5 次、
# 多耗 10 万+ tokens 的案例）。
_MAX_FORCED_CONTINUATIONS = 1


def _is_effective_tool_failure(tool_name: str, result: AgentToolExecutionResult) -> bool:
    """Count bounded RPA healing as a failed attempt for loop protection."""
    if not result.ok:
        return True
    return bool(
        tool_name == "run_browser_task"
        and isinstance(result.data, dict)
        and result.data.get("reasonCode") == "rpa_bounded_healing_completed"
    )


# ── 子智能体定义 ─────────────────────────────────────────────────


@dataclass
class SubAgentDefinition:
    """子智能体定义。"""

    name: str  # 子智能体名称（如 "workflow"）
    description: str  # 给主智能体看到的描述
    system_prompt: str  # 子智能体的系统提示
    tools: list[str]  # 子智能体可用的工具名称列表
    upfront_tools: list[str] = field(default_factory=list)  # 高频工具直接注入完整 schema
    max_steps: int = 5  # 子智能体最大 LLM 步数
    max_parallel_tools: int = 3  # 单步最大并行工具数（1 = 顺序执行）
    concurrency_mode: Literal["serial", "read_only"] = "serial"  # 主智能体并发调度契约
    execution_strategy: Literal["auto", "react", "plan_and_execute"] = "react"
    prompt_manifest: Any | None = None  # final runtime prompt attribution; never contains prompt text


@dataclass
class SubAgentResult:
    """子智能体执行结果。"""

    ok: bool
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tokens: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    needs_continuation: bool = False  # 步数耗尽但任务未完成，建议主智能体续传
    execution_report: dict[str, Any] = field(default_factory=dict)  # 结构化执行报告
    approval_required: bool = False
    approval_requests: list[dict[str, Any]] = field(default_factory=list)
    resume_snapshot: dict[str, Any] | None = None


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
    max_steps: int | None = Field(
        default=None,
        alias="maxSteps",
        ge=1,
        le=50,
        description="最大执行步数（可选，覆盖子智能体默认值，1-50）",
    )
    execution_strategy: Literal["auto", "react", "plan_and_execute"] | None = Field(
        default=None,
        alias="executionStrategy",
        description="执行策略覆盖：auto / react / plan_and_execute；默认使用子智能体定义",
    )


# ── 子智能体执行引擎 ──────────────────────────────────────────────


ProgressCallback = Callable[[dict[str, Any]], Awaitable[None] | None]


async def _emit_progress(callback: ProgressCallback | None, event: dict[str, Any]) -> None:
    if callback is None:
        return
    result = callback(event)
    if result is not None:
        await result


@subagent_lifecycle
async def run_subagent(
    definition: SubAgentDefinition,
    task: str,
    *,
    tool_registry: AgentToolRegistry,
    model_name: str,
    model_config: Any,
    workflow_id: str | None = None,
    workspace_id: str | None = None,
    actor_user_id: str | None = None,
    conversation_id: str | None = None,
    session: AsyncSession | None = None,
    progress_callback: ProgressCallback | None = None,
    abort_signal: AbortSignal | None = None,
    max_steps_override: int | None = None,
    execution_strategy_override: str | None = None,
    dry_run: bool = False,
    initial_workflow_preview: dict[str, Any] | None = None,
    initial_block_id_mapping: dict[str, str] | None = None,
    approved_tool_call_keys: set[str] | None = None,
    approval_mode: str = "risk_only",
    resume_snapshot: dict[str, Any] | None = None,
    preapproved_tool_names: set[str] | None = None,
) -> SubAgentResult:
    """运行子智能体：独立 LLM 调用循环 + 工具执行。

    max_steps_override: 如果提供，只能收紧 definition.max_steps，不能放大子智能体预算
    execution_strategy_override: 主智能体可显式覆盖 auto / react / plan_and_execute
    dry_run: 继承主 Agent 的预览模式；工作流编辑工具在该模式下禁止落库
    """
    span_id = f"sub-{uuid.uuid4().hex[:12]}"
    span_start = time.time()

    # 确定实际使用的 max_steps
    effective_max_steps = (
        min(max_steps_override, definition.max_steps) if max_steps_override is not None else definition.max_steps
    )
    strategy_decision = resolve_subagent_execution_strategy(
        task,
        execution_strategy_override or definition.execution_strategy,
    )
    strategy_metadata = strategy_decision.to_dict()
    if resume_snapshot and isinstance(resume_snapshot.get("executionStrategy"), dict):
        strategy_metadata = dict(resume_snapshot["executionStrategy"])
    selected_at_start = str(strategy_metadata.get("selected") or strategy_decision.selected)
    strategy_score_at_start = int(strategy_metadata.get("score") or 0)

    logger.info(
        "Sub-agent spanStart: spanId=%s name=%s task=%s tools=%s maxSteps=%d strategy=%s score=%d dryRun=%s",
        span_id,
        definition.name,
        safe_log_preview(task, 200),
        definition.tools,
        effective_max_steps,
        selected_at_start,
        strategy_score_at_start,
        dry_run,
    )
    await _emit_progress(
        progress_callback,
        {
            "type": "subagent_started",
            "spanId": span_id,
            "name": definition.name,
            "task": safe_log_preview(task, 200),
            "executionStrategy": selected_at_start,
            "strategyScore": strategy_score_at_start,
        },
    )
    await _emit_progress(
        progress_callback,
        {
            "type": "subagent_strategy_selected",
            "spanId": span_id,
            "name": definition.name,
            **strategy_metadata,
        },
    )

    current_time = datetime.now(ZoneInfo(settings.app_timezone)).strftime("%Y-%m-%d %H:%M:%S")
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                f"{append_subagent_clarification_protocol(definition.system_prompt)}\n\n"
                f"当前时间：{current_time}（{settings.app_timezone}）"
            ),
        },
        {"role": "user", "content": task},
    ]

    sub_tools = _build_subagent_tools(definition, tool_registry)

    all_tool_calls: list[dict[str, Any]] = []
    all_errors: list[str] = []
    current_workflow_preview = initial_workflow_preview
    current_block_id_mapping = dict(initial_block_id_mapping or {})
    total_tokens = {"prompt": 0, "completion": 0, "total": 0}
    tool_budget_reservations: dict[str, int] = {}
    # 记录每个工具收到"预算已耗尽"提示的次数；重复调用说明模型无法收敛，需终止循环。
    budget_limit_notifications: dict[str, int] = {}
    consecutive_tool_failures: dict[str, int] = {}
    retry_limit_reached = False
    approved_keys = approved_tool_call_keys or set()
    trusted_tool_names = frozenset(preapproved_tool_names or ())
    last_content = ""
    model_finished_naturally = False  # True = 模型主动结束（无工具调用）
    start_step = 0
    replay_tool_calls: list[dict[str, Any]] | None = None
    replay_content = ""
    active_plan: dict[str, Any] | None = None
    plan_runtime: PlanRuntimeState | None = None
    plan_verifiers = create_default_plan_verifier_registry()
    plan_source = ""
    replan_count = 0
    replan_reasons: list[str] = []
    plan_step_index = 0
    forced_continuations = 0
    if resume_snapshot:
        messages = list(resume_snapshot.get("messages") or messages)
        all_tool_calls = list(resume_snapshot.get("allToolCalls") or [])
        total_tokens.update(resume_snapshot.get("tokens") or {})
        tool_budget_reservations.update(resume_snapshot.get("toolBudgetReservations") or {})
        current_workflow_preview = resume_snapshot.get("workflowPreview", current_workflow_preview)
        current_block_id_mapping.update(resume_snapshot.get("blockIdMapping") or {})
        start_step = max(0, int(resume_snapshot.get("step") or 0))
        replay_tool_calls = list(resume_snapshot.get("pendingToolCalls") or [])
        replay_content = str(resume_snapshot.get("content") or "")
        active_plan = resume_snapshot.get("activePlan")
        plan_source = str(resume_snapshot.get("planSource") or "")
        replan_count = max(0, int(resume_snapshot.get("replanCount") or 0))
        replan_reasons = [str(item) for item in resume_snapshot.get("replanReasons") or []]
        plan_step_index = max(0, int(resume_snapshot.get("planStepIndex") or 0))
        forced_continuations = max(0, int(resume_snapshot.get("forcedContinuations") or 0))
        stored_plan_runtime = resume_snapshot.get("planRuntime")
        if isinstance(stored_plan_runtime, dict):
            plan_runtime = PlanRuntimeState.model_validate(stored_plan_runtime)
        elif isinstance(active_plan, dict):
            plan_runtime = PlanRuntimeState.from_plan(active_plan)
            plan_runtime.current_step_index = plan_step_index

    lifecycle = active_lifecycle.get()
    if lifecycle:
        messages = await lifecycle.before(messages)

    selected_strategy = str(strategy_metadata.get("selected") or strategy_decision.selected)
    if selected_strategy == "plan_and_execute" and not resume_snapshot:
        await release_transaction_before_external_wait(session)
        active_plan, clarification, plan_tokens, plan_source = await await_with_abort(
            _request_subagent_plan(
                system_prompt=messages[0]["content"],
                task=task,
                model_name=model_name,
                model_config=model_config,
            ),
            abort_signal,
            context=f"subagent_plan:{definition.name}",
        )
        for key in total_tokens:
            total_tokens[key] += plan_tokens.get(key, 0)
        if clarification:
            execution_report = {
                "agentName": definition.name,
                "ok": True,
                "needsContinuation": False,
                "executionStrategy": strategy_metadata,
                "plan": None,
                "planSource": "clarification",
                "replanCount": 0,
            }
            await _emit_progress(
                progress_callback,
                {
                    "type": "subagent_completed",
                    "spanId": span_id,
                    "name": definition.name,
                    "ok": True,
                    "needsContinuation": False,
                    "toolCallCount": 0,
                    "errorCount": 0,
                    "tokens": total_tokens,
                    "durationMs": int((time.time() - span_start) * 1000),
                    "executionReport": execution_report,
                },
            )
            return SubAgentResult(
                ok=True,
                content=clarification,
                tokens=total_tokens,
                execution_report=execution_report,
            )
        if active_plan is not None:
            plan_runtime = PlanRuntimeState.from_plan(active_plan)
            messages[0]["content"] += render_subagent_execution_plan(active_plan)
            await _emit_progress(
                progress_callback,
                {
                    "type": "subagent_plan_created",
                    "spanId": span_id,
                    "name": definition.name,
                    "stepCount": len(active_plan.get("steps") or []),
                    "source": plan_source,
                },
            )

    for step in range(start_step, effective_max_steps):
        if abort_signal and abort_signal.is_aborted:
            logger.info("Sub-agent aborted by signal: spanId=%s", span_id)
            all_errors.append(f"任务已取消: {abort_signal.reason}")
            break

        step_start = time.time()
        step_had_tool_failure = False
        step_invalidated_plan = False
        step_tool_results: list[dict[str, Any]] = []
        replaying_approved_calls = replay_tool_calls is not None
        if replaying_approved_calls:
            content = replay_content
            tokens = {"prompt": 0, "completion": 0, "total": 0}
            api_tool_calls = replay_tool_calls
            finish_reason = "tool_calls"
            replay_tool_calls = None
        try:
            if not replaying_approved_calls:
                await release_transaction_before_external_wait(session)
                execution_messages = messages
                if selected_strategy == "plan_and_execute" and active_plan is not None:
                    if plan_runtime is not None:
                        plan_runtime.start_current_step()
                        plan_step_index = plan_runtime.current_step_index
                    execution_messages = [
                        *compact_plan_execution_messages(messages),
                        {"role": "system", "content": render_current_plan_step(active_plan, plan_step_index)},
                        {"role": "system", "content": render_plan_ledger(plan_runtime)},
                    ]
                execution_messages, model_tools = await model_request(execution_messages, sub_tools)
                content, tokens, api_tool_calls, finish_reason = await await_with_abort(
                    _call_subagent_model(execution_messages, model_name, model_config, model_tools),
                    abort_signal,
                    context=f"subagent_model:{definition.name}",
                )
                content, tokens, api_tool_calls, finish_reason = await model_response(
                    content,
                    tokens,
                    api_tool_calls,
                    finish_reason,
                )
        except AbortError:
            raise
        except Exception as exc:
            error_message = f"子智能体模型调用失败：{str(exc)[:500]}"
            logger.warning(
                "Sub-agent model call failed: spanId=%s name=%s step=%d/%d error=%s",
                span_id,
                definition.name,
                step + 1,
                effective_max_steps,
                str(exc)[:500],
            )
            all_errors.append(error_message)
            last_content = error_message
            await _emit_progress(
                progress_callback,
                {
                    "type": "subagent_model_step",
                    "spanId": span_id,
                    "name": definition.name,
                    "step": step + 1,
                    "maxSteps": effective_max_steps,
                    "toolCalls": [],
                    "tokens": {},
                    "finishReason": "error",
                    "durationMs": int((time.time() - step_start) * 1000),
                },
            )
            break
        last_content = content
        for k in total_tokens:
            total_tokens[k] += tokens.get(k, 0)
        step_duration_ms = int((time.time() - step_start) * 1000)

        logger.info(
            "Sub-agent modelStep: spanId=%s step=%d/%d contentLen=%d "
            "toolCalls=%s tokens=%s durationMs=%d finishReason=%s",
            span_id,
            step + 1,
            effective_max_steps,
            len(content or ""),
            [tc.get("name") for tc in (api_tool_calls or [])],
            tokens,
            step_duration_ms,
            finish_reason or "",
        )
        if not replaying_approved_calls:
            await _emit_progress(
                progress_callback,
                {
                    "type": "subagent_model_step",
                    "spanId": span_id,
                    "name": definition.name,
                    "step": step + 1,
                    "maxSteps": effective_max_steps,
                    "toolCalls": [tc.get("name") for tc in (api_tool_calls or [])],
                    "tokens": tokens,
                    "finishReason": finish_reason,
                    "durationMs": step_duration_ms,
                },
            )

        if api_tool_calls:
            for tc in api_tool_calls:
                arguments = tc["arguments"]
                if tc["name"] == "edit_workflow":
                    # These fields are request-scoped safety context.  They must
                    # never be chosen by the sub-agent model: otherwise a model
                    # can silently turn a real edit into a dry run (or target a
                    # different workflow).
                    arguments.pop("workflow_id", None)
                    arguments.pop("workspace_id", None)
                    arguments.pop("dry_run", None)
                    if workflow_id:
                        arguments["workflowId"] = workflow_id
                    if workspace_id:
                        arguments["workspaceId"] = workspace_id
                    arguments["dryRun"] = dry_run
                else:
                    if workflow_id and "workflowId" not in arguments and "workflow_id" not in arguments:
                        arguments["workflowId"] = workflow_id
                    if workspace_id and "workspaceId" not in arguments and "workspace_id" not in arguments:
                        arguments["workspaceId"] = workspace_id

            # Persist the enforced arguments in the model transcript.  Keeping
            # the model's original dryRun=true call here made later turns think
            # every edit was still only a preview.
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
            if not replaying_approved_calls:
                messages.append(assistant_msg)

            approval_requests = []
            for tc in api_tool_calls:
                pending_key = approval_key(tc["name"], tc["arguments"])
                if (
                    requires_confirmation(
                        tc["name"],
                        tc["arguments"],
                        dry_run=dry_run,
                        approval_mode=approval_mode,
                        definition=tool_registry.get(tc["name"]),
                    )
                    and tc["name"] not in trusted_tool_names
                    and pending_key not in approved_keys
                ):
                    approval_requests.append(
                        {
                            "tool": tc["name"],
                            "arguments": tc["arguments"],
                            "approvalKey": pending_key,
                            "subagentName": definition.name,
                        }
                    )
            if approval_requests:
                return SubAgentResult(
                    ok=True,
                    content="子智能体等待用户批准后继续执行。",
                    tool_calls=all_tool_calls,
                    tokens=total_tokens,
                    approval_required=True,
                    approval_requests=approval_requests,
                    resume_snapshot={
                        "messages": messages,
                        "allToolCalls": all_tool_calls,
                        "tokens": total_tokens,
                        "toolBudgetReservations": tool_budget_reservations,
                        "step": step,
                        "pendingToolCalls": api_tool_calls,
                        "content": content,
                        "workflowPreview": current_workflow_preview,
                        "blockIdMapping": current_block_id_mapping,
                        "executionStrategy": strategy_metadata,
                        "activePlan": active_plan,
                        "planSource": plan_source,
                        "replanCount": replan_count,
                        "replanReasons": replan_reasons,
                        "planStepIndex": plan_step_index,
                        "forcedContinuations": forced_continuations,
                        "planRuntime": (
                            plan_runtime.model_dump(by_alias=True, mode="json") if plan_runtime is not None else None
                        ),
                    },
                )

            # Abort 检查：工具执行前检测取消信号
            if abort_signal and abort_signal.is_aborted:
                logger.info("Sub-agent tool execution aborted: spanId=%s", span_id)
                all_errors.append(f"任务已取消: {abort_signal.reason}")
                break

            async def _execute_single_tool(tc: dict[str, Any]) -> tuple[Any, dict[str, Any], int, str, dict[str, Any]]:
                """执行单个工具调用，返回 (result, result_dict, duration_ms, tool_name, arguments)。

                对齐 Sim 的 Promise.allSettled 模式：单个工具异常不会中断其他并行工具。
                """
                nonlocal retry_limit_reached
                tool_name = tc["name"]
                arguments = tc["arguments"]
                if plan_runtime is not None:
                    plan_runtime.record_action_fingerprint(tool_name, arguments)
                if tool_name == "edit_workflow":
                    # Keep this in sync with the approval path above.  A replay
                    # or direct execution must not restore model-supplied
                    # workflow/dry-run values.
                    arguments.pop("workflow_id", None)
                    arguments.pop("workspace_id", None)
                    arguments.pop("dry_run", None)
                    if workflow_id:
                        arguments["workflowId"] = workflow_id
                    if workspace_id:
                        arguments["workspaceId"] = workspace_id
                    arguments["dryRun"] = dry_run
                else:
                    if workflow_id and "workflowId" not in arguments and "workflow_id" not in arguments:
                        arguments["workflowId"] = workflow_id
                    if workspace_id and "workspaceId" not in arguments and "workspace_id" not in arguments:
                        arguments["workspaceId"] = workspace_id

                failure_limit = _CONSECUTIVE_FAILURE_LIMITS.get(tool_name)
                if failure_limit is not None and consecutive_tool_failures.get(tool_name, 0) >= failure_limit:
                    retry_limit_reached = True
                    result = AgentToolExecutionResult(
                        ok=False,
                        summary=f"{tool_name} 连续失败，已停止重复调用",
                        data={
                            "retryBlocked": True,
                            "maxConsecutiveFailures": failure_limit,
                        },
                        errors=["同一RPA工具连续失败两次，必须先修复原因或等待外部状态变化"],
                    )
                    return result, result.to_dict(), 0, tool_name, arguments

                tool_limit = SUBAGENT_TOOL_CALL_LIMITS.get(tool_name)
                if tool_limit is not None:
                    reserved = tool_budget_reservations.get(tool_name, 0)
                    if reserved >= tool_limit:
                        budget_limit_notifications[tool_name] = budget_limit_notifications.get(tool_name, 0) + 1
                        result = AgentToolExecutionResult(
                            ok=True,
                            summary=f"子智能体本轮 {tool_name} 已达到系统最大调用次数，请基于已有结果继续完成任务。",
                            data={
                                "limitReached": True,
                                "maxCalls": tool_limit,
                                "reservedCalls": reserved,
                            },
                        )
                        return result, result.to_dict(), 0, tool_name, arguments
                    tool_budget_reservations[tool_name] = reserved + 1

                tool_start = time.time()
                await _emit_progress(
                    progress_callback,
                    {
                        "type": "subagent_tool_started",
                        "spanId": span_id,
                        "name": definition.name,
                        "tool": tool_name,
                        "arguments": arguments,
                    },
                )

                try:
                    if tool_name == "search_tools":
                        result = search_subagent_tools(definition.tools, tool_registry, arguments)
                    elif tool_name == "load_tool_detail":
                        result = load_subagent_tool_detail(definition.tools, tool_registry, arguments)
                    else:
                        runtime_context = None
                        if tool_name in {"run_browser_task", "cancel_browser_task"}:
                            runtime_context = {}
                            if actor_user_id:
                                runtime_context["actor_user_id"] = actor_user_id
                            if workspace_id:
                                runtime_context["workspace_id"] = workspace_id
                            if conversation_id:
                                runtime_context["conversation_id"] = conversation_id
                        if dry_run and tool_name == "edit_workflow":
                            runtime_context = dict(runtime_context or {})
                            if current_workflow_preview is not None:
                                runtime_context["current_workflow"] = current_workflow_preview
                            if current_block_id_mapping:
                                runtime_context["block_id_mapping"] = current_block_id_mapping
                        result = await await_with_abort(
                            tool_registry.execute(
                                tool_name,
                                arguments,
                                session=session,
                                runtime_context=runtime_context,
                            ),
                            abort_signal,
                            context=f"subagent_tool:{definition.name}:{tool_name}",
                        )
                except AbortError:
                    raise
                except Exception as exc:
                    result = AgentToolExecutionResult(
                        ok=False,
                        summary=f"工具 {tool_name} 执行异常",
                        errors=[str(exc)],
                    )
                effective_failure = _is_effective_tool_failure(tool_name, result)
                if failure_limit is not None:
                    consecutive_tool_failures[tool_name] = (
                        consecutive_tool_failures.get(tool_name, 0) + 1 if effective_failure else 0
                    )
                result_dict = result.to_dict()
                tool_duration_ms = int((time.time() - tool_start) * 1000)

                return result, result_dict, tool_duration_ms, tool_name, arguments

            max_parallel = min(definition.max_parallel_tools, len(api_tool_calls))

            if max_parallel > 1:
                # 并行执行（对齐 Sim 的 Promise.allSettled 模式）
                logger.info(
                    "Sub-agent executing %d tools in parallel (max=%d): spanId=%s step=%d",
                    len(api_tool_calls),
                    max_parallel,
                    span_id,
                    step + 1,
                )
                semaphore = asyncio.Semaphore(max_parallel)

                async def _execute_with_semaphore(tc: dict[str, Any]):
                    async with semaphore:
                        return await _execute_single_tool(tc)

                results = await asyncio.gather(
                    *[_execute_with_semaphore(tc) for tc in api_tool_calls],
                    return_exceptions=False,
                )

                # 顺序处理结果（load_tool_detail 副作用、消息追加、日志、进度）
                for tc, (result, result_dict, tool_duration_ms, tool_name, arguments) in zip(api_tool_calls, results):
                    if result.ok and tool_name == "load_tool_detail":
                        loaded_schemas = result.data.get("toolSchemas") if isinstance(result.data, dict) else None
                        if isinstance(loaded_schemas, list):
                            existing_names = {tool["function"]["name"] for tool in sub_tools}
                            for schema in loaded_schemas:
                                function = schema.get("function") if isinstance(schema, dict) else None
                                loaded_name = function.get("name") if isinstance(function, dict) else None
                                if (
                                    loaded_name
                                    and loaded_name not in existing_names
                                    and loaded_name not in SUBAGENT_DISCOVERY_TOOL_NAMES
                                ):
                                    sub_tools.append(schema)
                                    existing_names.add(loaded_name)

                    all_tool_calls.append(
                        {
                            "name": tool_name,
                            "arguments": arguments,
                            "result": result_dict,
                            "durationMs": tool_duration_ms,
                        }
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(result_dict, ensure_ascii=False, default=str),
                        }
                    )

                    log_fn = logger.info if result.ok else logger.warning
                    log_fn(
                        "Sub-agent toolDone: spanId=%s tool=%s ok=%s durationMs=%d summary=%s",
                        span_id,
                        tool_name,
                        result.ok,
                        tool_duration_ms,
                        safe_log_preview(result.summary, 200),
                    )
                    await _emit_progress(
                        progress_callback,
                        {
                            "type": "subagent_tool_completed",
                            "spanId": span_id,
                            "name": definition.name,
                            "tool": tool_name,
                            "ok": result.ok,
                            "summary": result.summary,
                            "errors": result.errors or [],
                            "durationMs": tool_duration_ms,
                        },
                    )

                    if _is_effective_tool_failure(tool_name, result):
                        step_had_tool_failure = True
                        if tool_name not in _NON_FATAL_REACT_TOOLS:
                            all_errors.extend(result.errors or [result.summary])
                    elif _tool_result_invalidates_plan(result_dict):
                        step_invalidated_plan = True
                    if plan_runtime is not None:
                        step_tool_results.append(result_dict)
            else:
                # 顺序执行
                for tc in api_tool_calls:
                    if abort_signal and abort_signal.is_aborted:
                        logger.info("Sub-agent tool execution aborted: spanId=%s", span_id)
                        all_errors.append(f"任务已取消: {abort_signal.reason}")
                        break

                    result, result_dict, tool_duration_ms, tool_name, arguments = await _execute_single_tool(tc)

                    if result.ok and tool_name == "edit_workflow":
                        preview = result.data.get("workflowPreview") if isinstance(result.data, dict) else None
                        if isinstance(preview, dict):
                            current_workflow_preview = preview
                        mapping = result.data.get("idMapping") if isinstance(result.data, dict) else None
                        if isinstance(mapping, dict):
                            current_block_id_mapping.update({str(k): str(v) for k, v in mapping.items()})

                    if result.ok and tool_name == "load_tool_detail":
                        loaded_schemas = result.data.get("toolSchemas") if isinstance(result.data, dict) else None
                        if isinstance(loaded_schemas, list):
                            existing_names = {tool["function"]["name"] for tool in sub_tools}
                            for schema in loaded_schemas:
                                function = schema.get("function") if isinstance(schema, dict) else None
                                loaded_name = function.get("name") if isinstance(function, dict) else None
                                if (
                                    loaded_name
                                    and loaded_name not in existing_names
                                    and loaded_name not in SUBAGENT_DISCOVERY_TOOL_NAMES
                                ):
                                    sub_tools.append(schema)
                                    existing_names.add(loaded_name)

                    all_tool_calls.append(
                        {
                            "name": tool_name,
                            "arguments": arguments,
                            "result": result_dict,
                            "durationMs": tool_duration_ms,
                        }
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(result_dict, ensure_ascii=False),
                        }
                    )

                    log_fn = logger.info if result.ok else logger.warning
                    log_fn(
                        "Sub-agent toolDone: spanId=%s tool=%s ok=%s durationMs=%d summary=%s",
                        span_id,
                        tool_name,
                        result.ok,
                        tool_duration_ms,
                        safe_log_preview(result.summary, 200),
                    )
                    await _emit_progress(
                        progress_callback,
                        {
                            "type": "subagent_tool_completed",
                            "spanId": span_id,
                            "name": definition.name,
                            "tool": tool_name,
                            "ok": result.ok,
                            "summary": result.summary,
                            "errors": result.errors or [],
                            "durationMs": tool_duration_ms,
                        },
                    )

                    if _is_effective_tool_failure(tool_name, result):
                        step_had_tool_failure = True
                        if tool_name not in _NON_FATAL_REACT_TOOLS:
                            all_errors.extend(result.errors or [result.summary])
                    elif _tool_result_invalidates_plan(result_dict):
                        step_invalidated_plan = True
                    if plan_runtime is not None:
                        step_tool_results.append(result_dict)

            if retry_limit_reached:
                last_content = "RPA 工具连续失败两次，已停止自动重试；请先处理最近一次错误后再继续。"
                model_finished_naturally = True
                break

            repeated_budget_tool = next(
                (name for name, count in budget_limit_notifications.items() if count >= 2),
                None,
            )
            if repeated_budget_tool is not None:
                # 模型在收到"预算已耗尽"后仍重复调用同一工具：继续跑只会原地打转。
                # 按"步数耗尽但有进展"语义交回主智能体（不标记为模型主动收敛）。
                last_content = (
                    f"{repeated_budget_tool} 本轮调用预算已耗尽，已停止重复调用；"
                    "请基于已有结果向用户说明进展、剩余工作与所需支持。"
                )
                break

            if selected_strategy == "plan_and_execute" and plan_runtime is not None and step_tool_results:
                completed_step = plan_runtime.current_step()
                if completed_step is None:
                    break
                aggregate = plan_verifiers.verify(definition.name, completed_step, step_tool_results)
                plan_runtime.apply_observation(aggregate)
                plan_step_index = plan_runtime.current_step_index
                active_plan = plan_runtime.model_dump(
                    by_alias=True,
                    mode="json",
                    exclude={
                        "recent_fingerprints",
                        "stagnant_observations",
                        "confirmed_facts",
                        "failed_paths",
                        "blockers",
                    },
                )
                if aggregate.outcome == "passed" and completed_step is not None:
                    messages.append(
                        {
                            "role": "system",
                            "content": (
                                f"计划步骤 {completed_step.id} 已通过 Verifier，"
                                "运行时已将该步骤标记为完成。下一轮只执行新的当前步骤。"
                            ),
                        }
                    )
                else:
                    step_had_tool_failure = True
                if aggregate.requires_replan or plan_runtime.is_repeating() or plan_runtime.stagnant_observations >= 3:
                    step_invalidated_plan = True
                if aggregate.outcome == "blocked":
                    last_content = "当前计划步骤被外部状态阻塞，需要用户操作或等待外部条件变化后继续。"
                    model_finished_naturally = True
                    break

            if (
                selected_strategy == "plan_and_execute"
                and (step_had_tool_failure or step_invalidated_plan)
                and replan_count < 1
                and step + 1 < effective_max_steps
            ):
                observations = [
                    {
                        "tool": item.get("name"),
                        "ok": (item.get("result") or {}).get("ok"),
                        "summary": (item.get("result") or {}).get("summary"),
                        "errors": (item.get("result") or {}).get("errors") or [],
                    }
                    for item in all_tool_calls[-6:]
                ]
                replan_reason = "tool_failure" if step_had_tool_failure else "plan_invalidated_by_observation"
                replan_reasons.append(replan_reason)
                await release_transaction_before_external_wait(session)
                revised_plan, clarification, replan_tokens, revised_source = await await_with_abort(
                    _request_subagent_plan(
                        system_prompt=messages[0]["content"],
                        task=task,
                        model_name=model_name,
                        model_config=model_config,
                        previous_plan=active_plan,
                        observations=observations,
                    ),
                    abort_signal,
                    context=f"subagent_replan:{definition.name}",
                )
                for key in total_tokens:
                    total_tokens[key] += replan_tokens.get(key, 0)
                replan_count += 1
                if clarification:
                    last_content = clarification
                    model_finished_naturally = True
                    break
                if revised_plan is not None:
                    if plan_runtime is None:
                        plan_runtime = PlanRuntimeState.from_plan(revised_plan)
                    else:
                        plan_runtime.apply_revised_plan(revised_plan)
                    active_plan = plan_runtime.model_dump(
                        by_alias=True,
                        mode="json",
                        exclude={
                            "recent_fingerprints",
                            "stagnant_observations",
                            "confirmed_facts",
                            "failed_paths",
                            "blockers",
                        },
                    )
                    plan_step_index = plan_runtime.current_step_index
                    plan_source = revised_source
                    messages[0]["content"] += render_subagent_execution_plan(
                        revised_plan,
                        revision=replan_count,
                    )
                    await _emit_progress(
                        progress_callback,
                        {
                            "type": "subagent_replanned",
                            "spanId": span_id,
                            "name": definition.name,
                            "replanCount": replan_count,
                            "stepCount": len(revised_plan.get("steps") or []),
                            "source": revised_source,
                        },
                    )
        else:
            if (
                selected_strategy == "plan_and_execute"
                and active_plan is not None
                and plan_runtime is not None
                and not plan_runtime.completed
                and replan_count == 0
                and forced_continuations < _MAX_FORCED_CONTINUATIONS
            ):
                forced_continuations += 1
                exhausted_tools = sorted(
                    name
                    for name, reserved in tool_budget_reservations.items()
                    if SUBAGENT_TOOL_CALL_LIMITS.get(name) is not None and reserved >= SUBAGENT_TOOL_CALL_LIMITS[name]
                )
                if exhausted_tools:
                    # 预算耗尽后再催"调用工具"只会逼出更多无效步骤：让模型直接收敛。
                    nudge = (
                        f"工具 {', '.join(exhausted_tools)} 的调用预算已耗尽，不会再被执行。"
                        "请基于已有工具结果直接总结；如任务因外部阻塞无法完成，请明确说明阻塞原因。"
                    )
                else:
                    nudge = "计划尚未完成，不能提前总结。请调用工具完成当前计划步骤，或明确返回无法继续的外部阻塞。"
                messages.append({"role": "system", "content": nudge})
                continue
            model_finished_naturally = True  # 模型无工具调用，主动结束
            break

    span_duration_ms = int((time.time() - span_start) * 1000)

    # 判断是否需要续传：步数耗尽但模型未完成（仍在工具调用中）
    # abort 导致的不算续传（用户主动取消）
    aborted = abort_signal and abort_signal.is_aborted
    needs_continuation = not model_finished_naturally and not aborted and len(all_tool_calls) > 0

    # 如果步数耗尽但有进展，不算失败（ok=True + needsContinuation=True）
    # 只有真正的工具错误或 abort 才算失败
    real_errors = [e for e in all_errors if "任务已取消" not in e]
    ok = len(real_errors) == 0 if needs_continuation else len(all_errors) == 0

    # ── 构建结构化执行报告（供主智能体精确续传）──────────────────
    execution_report = _build_execution_report(
        all_tool_calls,
        definition.name,
        workflow_id,
        ok,
        needs_continuation,
        all_errors,
    )
    if definition.name == "research":
        source_failures = execution_report.get("failures") or []
        if source_failures and ok:
            execution_report["status"] = "partial"
            execution_report["warningCount"] = len(source_failures)
            execution_report["warnings"] = [
                {
                    "tool": item.get("tool"),
                    "summary": item.get("summary") or "该来源未能读取，已继续其他来源",
                }
                for item in source_failures[:10]
            ]
        else:
            execution_report["status"] = "succeeded" if ok else "failed"
    execution_report.update(
        {
            "executionStrategy": strategy_metadata,
            "plan": active_plan,
            "planSource": plan_source or None,
            "replanCount": replan_count,
            "replanReasons": replan_reasons,
            "planStepIndex": plan_step_index,
            "planRuntime": plan_runtime.model_dump(by_alias=True, mode="json") if plan_runtime is not None else None,
        }
    )
    if plan_runtime is not None:
        final_judgement = judge_plan_completion(plan_runtime)
        execution_report["finalJudge"] = final_judgement.model_dump(by_alias=True, mode="json")
        if model_finished_naturally and not final_judgement.passed and not aborted:
            ok = False
            execution_report["ok"] = False
            gap_ids = ", ".join(str(item.get("stepId")) for item in final_judgement.gaps[:5])
            judge_error = f"plan_final_judge:未通过步骤 {gap_ids}"
            if judge_error not in all_errors:
                all_errors.append(judge_error)
            execution_report["errors"] = all_errors

    # ── 自动 validate：workflow 子智能体完成 edit 后校验 DAG ─────
    edited_workflow = any(call.get("name") == "edit_workflow" for call in all_tool_calls)
    if definition.name == "workflow" and not aborted and edited_workflow:
        validation_result = await _auto_validate_workflow(
            workflow_id,
            session,
            workspace_id=workspace_id,
            dry_run=dry_run,
            tool_calls=all_tool_calls,
        )
        if validation_result:
            execution_report["dagValidation"] = validation_result
            if not validation_result.get("ok") and validation_result.get("checked", True):
                structural_issues = validation_result.get("issues", []) or ["工作流最终结构校验未通过"]
                execution_report["dagIssues"] = structural_issues
                execution_report["ok"] = False
                for issue in structural_issues:
                    tagged_issue = f"{WORKFLOW_FINAL_VALIDATION_ERROR_PREFIX}{issue}"
                    if tagged_issue not in all_errors:
                        all_errors.append(tagged_issue)
                execution_report["errors"] = all_errors
                ok = False

    # A valid dry-run is a completed preview, not an incomplete edit.  The
    # outer workflow copilot owns the user confirmation/apply step, so asking
    # the main agent to delegate again can only create duplicate preview calls.
    preview_ready = (
        dry_run and definition.name == "workflow" and edited_workflow and ok and not execution_report.get("dagIssues")
    )
    if preview_ready:
        needs_continuation = False
        execution_report["needsContinuation"] = False
        execution_report["previewReady"] = True

    # ── 构建续传提示（基于结构化报告）───────────────────────────
    content = last_content or ""
    continuation_hint = ""
    if preview_ready:
        content = (
            "已生成工作流变更预览，结构校验通过；当前未写入数据库。"
            "请使用“确认并应用”提交该预览，或关闭“编辑需确认”后再次发起编辑。"
        )
    elif needs_continuation:
        continuation_hint = _build_continuation_hint(execution_report, effective_max_steps)
    elif execution_report.get("dagIssues"):
        # 即使不需要续传，如果 DAG 有问题也要告知
        issues = execution_report["dagIssues"]
        continuation_hint = (
            "\n\n⚠ DAG 校验发现问题，请修复：\n"
            + "\n".join(f"- {issue}" for issue in issues[:5])
            + "\n请重新委派 workflow 子智能体修复这些连线问题。"
        )
    if continuation_hint:
        content = content + continuation_hint if content else continuation_hint

    logger.info(
        "Sub-agent spanEnd: spanId=%s name=%s ok=%s needsContinuation=%s "
        "toolCalls=%d errors=%d tokens=%s durationMs=%d",
        span_id,
        definition.name,
        ok,
        needs_continuation,
        len(all_tool_calls),
        len(all_errors),
        total_tokens,
        span_duration_ms,
    )
    await _emit_progress(
        progress_callback,
        {
            "type": "subagent_completed",
            "spanId": span_id,
            "name": definition.name,
            "ok": ok,
            "needsContinuation": needs_continuation,
            "toolCallCount": len(all_tool_calls),
            "errorCount": len(all_errors),
            "tokens": total_tokens,
            "durationMs": span_duration_ms,
            "executionStrategy": selected_strategy,
            "strategyScore": strategy_metadata.get("score", 0),
            "planStepCount": len((active_plan or {}).get("steps") or []),
            "replanCount": replan_count,
            "executionReport": execution_report,
        },
    )

    return SubAgentResult(
        ok=ok,
        content=content,
        tool_calls=all_tool_calls,
        tokens=total_tokens,
        errors=all_errors,
        needs_continuation=needs_continuation,
        execution_report=execution_report,
    )


def _build_execution_report(
    all_tool_calls: list[dict[str, Any]],
    agent_name: str,
    workflow_id: str | None,
    ok: bool,
    needs_continuation: bool,
    all_errors: list[str],
) -> dict[str, Any]:
    """从工具调用结果中提取结构化执行报告。

    报告包含：成功操作列表、失败操作列表、当前工作流状态快照。
    主智能体可据此精确规划续传任务。
    """
    successes: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    workflow_state: dict[str, Any] = {}

    for tc in all_tool_calls:
        name = tc.get("name", "")
        result = tc.get("result", {})
        tool_ok = result.get("ok", True)

        entry: dict[str, Any] = {"tool": name, "arguments": tc.get("arguments", {})}

        if tool_ok:
            entry["summary"] = result.get("summary", "")
            # 提取 edit_workflow 的操作结果
            if name == "edit_workflow":
                data = result.get("data", {})
                entry["operations"] = data.get("operations", 0)
                entry["nodeCount"] = data.get("nodeCount", 0)
                entry["edgeCount"] = data.get("edgeCount", 0)
                # 更新工作流状态快照（以最新一次为准）
                workflow_state = {
                    "nodeCount": data.get("nodeCount", 0),
                    "edgeCount": data.get("edgeCount", 0),
                    "lint": data.get("lint", {}),
                }
            successes.append(entry)
        else:
            entry["errors"] = result.get("errors", []) or [result.get("summary", "")]
            failures.append(entry)

        # 提取 skipped items
        data = result.get("data", {})
        if isinstance(data, dict) and data.get("skippedItems"):
            for skip in data["skippedItems"]:
                skipped.append(
                    {
                        "tool": name,
                        "type": skip.get("type", ""),
                        "reason": skip.get("reason", ""),
                    }
                )

    report: dict[str, Any] = {
        "agentName": agent_name,
        "workflowId": workflow_id or "",
        "ok": ok,
        "needsContinuation": needs_continuation,
        "successCount": len(successes),
        "failureCount": len(failures),
        "skippedCount": len(skipped),
        "successes": successes,
        "failures": failures,
        "skipped": skipped,
        "workflowState": workflow_state,
        "errors": all_errors,
    }
    return report


def _build_continuation_hint(report: dict[str, Any], max_steps: int) -> str:
    """基于结构化执行报告构建精确续传提示。

    告诉主智能体：哪些步骤成功了、哪些失败了、当前工作流什么状态、下一步该做什么。
    """
    lines = [f"\n\n[部分完成] 子智能体步数（{max_steps}）已耗尽，以下是执行报告："]

    successes = report.get("successes", [])
    failures = report.get("failures", [])
    skipped = report.get("skipped", [])
    state = report.get("workflowState", {})

    # 当前状态
    if state:
        lines.append(f"\n当前工作流状态：{state.get('nodeCount', 0)} 个节点，{state.get('edgeCount', 0)} 条连线")
        lint = state.get("lint", {})
        if lint.get("hasIssues"):
            orphans = lint.get("orphanBlocks", [])
            dead_ends = lint.get("deadEndBlocks", [])
            if orphans:
                names = ", ".join(b.get("blockName") or b.get("blockId", "") for b in orphans)
                lines.append(f"  ⚠ 无入边的节点：{names}")
            if dead_ends:
                names = ", ".join(b.get("blockName") or b.get("blockId", "") for b in dead_ends)
                lines.append(f"  ⚠ 无出边的节点：{names}")

    # 成功步骤
    if successes:
        lines.append(f"\n已成功的操作（{len(successes)} 个）：")
        for s in successes:
            tool = s.get("tool", "")
            summary = s.get("summary", "")[:100]
            if tool == "edit_workflow":
                lines.append(
                    f"  ✓ {tool}: {s.get('operations', 0)} 个操作，"
                    f"{s.get('nodeCount', 0)} 节点/{s.get('edgeCount', 0)} 连线"
                )
            else:
                lines.append(f"  ✓ {tool}: {summary}")

    # 失败步骤
    if failures:
        lines.append(f"\n失败的操作（{len(failures)} 个）：")
        for f in failures:
            err_msgs = "; ".join(f.get("errors", []))[:100]
            lines.append(f"  ✗ {f.get('tool', '')}: {err_msgs}")

    # 被跳过的项
    if skipped:
        lines.append(f"\n被跳过的操作（{len(skipped)} 个）：")
        for s in skipped:
            lines.append(f"  ⊘ {s.get('tool', '')}: {s.get('reason', '')[:100]}")

    lines.append("\n请根据以上报告，重新委派 workflow 子智能体继续完成剩余工作。")
    lines.append("续传任务描述应包含：1) 已完成的操作摘要 2) 需要修复/继续的具体操作 3) 当前工作流状态")

    return "\n".join(lines)


async def _auto_validate_workflow(
    workflow_id: str | None,
    session: AsyncSession | None,
    *,
    workspace_id: str | None = None,
    dry_run: bool = False,
    tool_calls: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """只读校验 workflow 子智能体产出的 DAG。

    dry-run 时校验工具返回的预览快照；实际编辑时重新读取已持久化状态。
    校验不能再次调用 edit_workflow，否则会制造第二次编辑工具事件，并在
    非 dry-run 模式下触发一次无意义的工作流重写。
    """
    if not workflow_id:
        return None

    try:
        workflow = _latest_workflow_preview(tool_calls or []) if dry_run else None
        if workflow is None and session is not None:
            workflow = await workflow_service.get_workflow_db(session, workflow_id, tenant_id=workspace_id)
        if not workflow:
            return {
                "ok": False,
                "checked": False,
                "issues": ["无法读取待校验的工作流快照"],
                "lint": {},
            }

        issues: list[str] = []
        try:
            GraphPlanner(create_default_node_registry()).build_plan(
                workflow.get("nodes", []),
                workflow.get("edges", []),
            )
        except WorkflowValidationError as exc:
            issues.append(str(exc))

        lint = lint_workflow(workflow)
        if lint.get("hasIssues"):
            for key in (
                "orphanBlocks",
                "deadEndBlocks",
                "danglingEdges",
                "invalidReferences",
                "redundantEdges",
            ):
                items = lint.get(key, [])
                if items:
                    names = ", ".join(
                        str(
                            b.get("blockName")
                            or b.get("blockId")
                            or b.get("edgeId")
                            or (
                                f"{b.get('source')}[{b.get('sourceHandle') or '-'}]"
                                f"→{b.get('target')}[{b.get('targetHandle') or '-'}]"
                                if b.get("source") or b.get("target")
                                else b.get("reference")
                            )
                            or b
                        )
                        if isinstance(b, dict)
                        else str(b)
                        for b in items
                    )
                    issues.append(f"lint.{key}: {names}")
        return {
            "ok": not issues and not lint.get("hasIssues"),
            "checked": True,
            "issues": issues,
            "lint": lint,
        }
    except Exception as exc:
        logger.warning("Auto-validate failed: %s", exc)
        return {
            "ok": False,
            "checked": False,
            "issues": [f"自动校验失败: {exc}"],
            "lint": {},
        }


def _latest_workflow_preview(tool_calls: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the newest dry-run workflow snapshot emitted by edit_workflow."""

    for call in reversed(tool_calls):
        if call.get("name") != "edit_workflow":
            continue
        result = call.get("result")
        if not isinstance(result, dict):
            continue
        data = result.get("data")
        if isinstance(data, dict) and isinstance(data.get("workflowPreview"), dict):
            return data["workflowPreview"]
    return None


def _collect_block_id_mapping(tool_calls: list[dict[str, Any]]) -> dict[str, str]:
    """Merge model alias mappings emitted by successful edit_workflow calls."""

    mapping: dict[str, str] = {}
    for call in tool_calls:
        if call.get("name") != "edit_workflow":
            continue
        result = call.get("result")
        data = result.get("data") if isinstance(result, dict) else None
        item = data.get("idMapping") if isinstance(data, dict) else None
        if isinstance(item, dict):
            mapping.update({str(key): str(value) for key, value in item.items()})
    return mapping


def _build_subagent_tools(
    definition: SubAgentDefinition,
    tool_registry: AgentToolRegistry,
) -> list[dict[str, Any]]:
    """从 tool registry 中筛选子智能体可用工具，生成 OpenAI tools schema。

    使用 flatten_json_schema 递归解析 $ref/$defs，确保所有模型
    （包括弱工具调用模型）都能正确理解参数结构。
    """
    tools = build_subagent_discovery_tools()
    for tool_name in definition.tools:
        if not tool_registry.get(tool_name):
            logger.warning("Sub-agent tool not found in registry: %s", tool_name)
    # Keep only each specialist's high-frequency core schemas resident.  The
    # remaining internal tools still use progressive discovery/loading.
    for tool_name in definition.upfront_tools:
        if tool_name not in definition.tools:
            logger.warning(
                "Sub-agent upfront tool is outside its ownership scope: agent=%s tool=%s",
                definition.name,
                tool_name,
            )
            continue
        schema = build_subagent_loaded_tool_schema(tool_registry, tool_name)
        if schema:
            tools.append(schema)
    return tools


def _tool_result_invalidates_plan(result: dict[str, Any]) -> bool:
    """Recognize explicit tool signals that facts changed after planning."""
    data = result.get("data") if isinstance(result, dict) else None
    if not isinstance(data, dict):
        return False
    return any(
        data.get(key) is True for key in ("requiresReplan", "planInvalidated", "changedSincePlan", "staleObservation")
    )


async def _request_subagent_plan(
    *,
    system_prompt: str,
    task: str,
    model_name: str,
    model_config: Any,
    previous_plan: dict[str, Any] | None = None,
    observations: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any] | None, str, dict[str, int], str]:
    """Run an isolated no-tool planning call and return a validated bounded plan."""
    messages = build_subagent_planner_messages(
        system_prompt=system_prompt,
        task=task,
        previous_plan=previous_plan,
        observations=observations,
    )
    try:
        messages, _ = await model_request(messages, None)
        content, tokens, calls, finish_reason = await _call_subagent_model(
            messages,
            model_name,
            model_config,
            tools=None,
        )
        content, tokens, _, _ = await model_response(content, tokens, calls, finish_reason)
    except Exception as exc:
        logger.warning("Sub-agent planner call failed, using bounded fallback plan: %s", str(exc)[:500])
        plan, _ = parse_subagent_plan("", task)
        return plan, "", {"prompt": 0, "completion": 0, "total": 0}, "fallback_error"
    if is_subagent_clarification_request(content):
        return None, content.strip(), tokens, "clarification"
    plan, source = parse_subagent_plan(content, task)
    return plan, "", tokens, source


async def _call_subagent_model(
    messages: list[dict],
    model_name: str,
    model_config: Any,
    tools: list[dict] | None = None,
) -> tuple[str, dict[str, int], list[dict] | None, str | None]:
    """调用模型，返回 (content, tokens, tool_calls, finish_reason)。"""
    thinking_level = resolve_thinking_level(model_config=model_config)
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
            thinking_level=thinking_level,
        )
        return (
            response.text,
            {
                "prompt": response.input_tokens,
                "completion": response.output_tokens,
                "total": response.input_tokens + response.output_tokens,
            },
            response.tool_calls,
            response.finish_reason,
        )

    provider = create_provider("mock", "local://mock", "")
    response = await provider.chat_completion(
        model=model_name,
        messages=messages,
        thinking_level=thinking_level,
    )
    return (
        response.text,
        {
            "prompt": response.input_tokens,
            "completion": response.output_tokens,
            "total": response.input_tokens + response.output_tokens,
        },
        response.tool_calls,
        response.finish_reason,
    )
