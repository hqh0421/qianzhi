"""Agent runtime with LLM Tool Calling support.

对齐 Sim 的 agentic tool calling 模式：
1. 将 ToolRegistry 的工具 schema 注入 OpenAI tools 参数
2. 模型输出标准 tool_calls（框架保证 JSON 合法）
3. 执行工具 → 结果回灌 → 继续下一轮（最多 maxSteps 轮）
4. 规则 fallback：模型不可用或无 tool_calls 时走旧路径
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.agent.abort import AbortError, AbortSignal
from app.core.agent.copilot_payload import build_openai_tool_schemas
from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.core.agent.subagent import SubAgentRegistry, SubAgentInput, run_subagent
from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.tools.discovery import DISCOVERY_TOOL_NAMES, get_main_agent_upfront_tool_names
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.agent_runtime import AgentRuntimeRunRequest, AgentRuntimeRunResponse, AgentRuntimeToolCall

logger = get_logger("agent.runtime")

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None] | None]


def _build_main_agent_continuation_hint(name: str, report: dict[str, Any]) -> str:
    """为主智能体构建精确续传提示（基于子智能体的结构化执行报告）。

    告诉主智能体：子智能体做了什么、做到哪了、什么失败了、当前工作流状态、续传建议。
    """
    lines = [f"\n\n[续传建议] 子智能体 {name} 的步数已耗尽但任务未完成。以下是详细执行报告："]

    successes = report.get("successes", [])
    failures = report.get("failures", [])
    skipped = report.get("skipped", [])
    state = report.get("workflowState", {})

    # 当前工作流状态
    if state:
        node_count = state.get("nodeCount", 0)
        edge_count = state.get("edgeCount", 0)
        lines.append(f"\n当前工作流状态：{node_count} 个节点，{edge_count} 条连线")
        lint = state.get("lint", {})
        if lint.get("hasIssues"):
            orphans = lint.get("orphanBlocks", [])
            dead_ends = lint.get("deadEndBlocks", [])
            dangling = lint.get("danglingEdges", [])
            invalid_refs = lint.get("invalidReferences", [])
            if orphans:
                names = ", ".join(b.get("blockName") or b.get("blockId", "") for b in orphans)
                lines.append(f"  ⚠ 无入边节点（孤儿）：{names}")
            if dead_ends:
                names = ", ".join(b.get("blockName") or b.get("blockId", "") for b in dead_ends)
                lines.append(f"  ⚠ 无出边节点（死路）：{names}")
            if dangling:
                lines.append(f"  ⚠ 悬挂边：{len(dangling)} 条")
            if invalid_refs:
                lines.append(f"  ⚠ 无效引用：{len(invalid_refs)} 个")

    # 成功操作
    if successes:
        lines.append(f"\n已完成的操作（{len(successes)} 个）：")
        for s in successes:
            tool = s.get("tool", "")
            if tool == "edit_workflow":
                lines.append(
                    f"  ✓ edit_workflow: {s.get('operations', 0)} 个操作"
                    f"，{s.get('nodeCount', 0)} 节点，{s.get('edgeCount', 0)} 连线"
                )
            elif tool == "rename_workflow":
                lines.append(f"  ✓ rename_workflow: {s.get('summary', '')[:80]}")
            else:
                lines.append(f"  ✓ {tool}: {s.get('summary', '')[:80]}")

    # 失败操作
    if failures:
        lines.append(f"\n失败的操作（{len(failures)} 个）：")
        for f in failures:
            err_str = "; ".join(f.get("errors", []))[:120]
            lines.append(f"  ✗ {f.get('tool', '')}: {err_str}")

    # 被跳过
    if skipped:
        lines.append(f"\n被跳过的操作（{len(skipped)} 个）：")
        for s in skipped:
            lines.append(f"  ⊘ {s.get('tool', '')}: {s.get('reason', '')[:120]}")

    # 续传指令
    lines.append("\n【续传指令】请重新委派 workflow 子智能体，在任务描述中明确：")
    lines.append("1. 已完成的部分（避免重复操作）")
    lines.append("2. 需要继续创建/修复的具体节点和连线")
    lines.append("3. 如果存在孤儿节点或死路节点，请修复连线关系")
    if state.get("lint", {}).get("hasIssues"):
        lines.append("4. 使用 edit_workflow 的 connect 操作补全缺失的连线")

    return "\n".join(lines)


DEFAULT_CONTEXT_WINDOW_TOKENS = 128_000
CONTEXT_WINDOW_BY_MODEL_KEYWORD = [
    ("gpt-4.1", 1_047_576),
    ("gpt-4o", 128_000),
    ("o4", 200_000),
    ("o3", 200_000),
    ("o1", 200_000),
    ("claude", 200_000),
    ("deepseek", 64_000),
    ("qwen-long", 1_000_000),
    ("qwen", 128_000),
]


def _normalize_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    system_seen = False

    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "").strip()
        if role not in {"system", "user", "assistant", "tool"}:
            continue

        normalized_msg = dict(msg)
        content = normalized_msg.get("content")
        if content is None:
            normalized_msg["content"] = ""
        elif not isinstance(content, str):
            normalized_msg["content"] = json.dumps(content, ensure_ascii=False, default=str)

        if role == "system":
            if system_seen:
                logger.warning("Agent runtime dropped duplicate system message from history")
                continue
            system_seen = True

        normalized.append(normalized_msg)
    return normalized


async def _emit_progress(callback: ProgressCallback | None, event: dict[str, Any]) -> None:
    if callback is None:
        return
    result = callback(event)
    if result is not None:
        await result


def _infer_context_window(model_name: str, model_config: Any | None) -> tuple[int, str]:
    configured = getattr(model_config, "context_window", None) or getattr(model_config, "contextWindow", None)
    if isinstance(configured, int) and configured > 0:
        return configured, "model_config.context_window"

    normalized = (model_name or "").lower()
    for keyword, window in CONTEXT_WINDOW_BY_MODEL_KEYWORD:
        if keyword in normalized:
            return window, f"model_keyword:{keyword}"
    return DEFAULT_CONTEXT_WINDOW_TOKENS, "fallback"


def _completion_budget(model_config: Any | None) -> int:
    configured = getattr(model_config, "max_tokens", None)
    if isinstance(configured, int) and configured > 0:
        return min(configured, settings.agent_max_completion_tokens)
    return settings.agent_max_completion_tokens


def _estimate_payload_tokens(messages: list[dict], tools: list[dict] | None) -> dict[str, int]:
    message_text = json.dumps(messages, ensure_ascii=False, default=str)
    tool_text = json.dumps(tools or [], ensure_ascii=False, default=str)
    # Heuristic only: Chinese-heavy prompts are closer to 1-2 chars/token, JSON/English closer to 3-4.
    message_tokens = max(1, len(message_text) // 3)
    tool_tokens = max(0, len(tool_text) // 3)
    return {
        "messages": message_tokens,
        "tools": tool_tokens,
        "total": message_tokens + tool_tokens,
        "messageChars": len(message_text),
        "toolChars": len(tool_text),
    }


def _build_subagent_tool_schemas(subagent_registry: SubAgentRegistry) -> list[dict[str, Any]]:
    """为每个子智能体生成一个主智能体可调用的工具 schema。"""
    tools = []
    for agent in subagent_registry.list():
        tools.append({
            "type": "function",
            "function": {
                "name": agent.name,
                "description": agent.description,
                "parameters": SubAgentInput.model_json_schema(),
            },
        })
    return tools


def _resolve_requested_tool_names(request: AgentRuntimeRunRequest) -> set[str]:
    requested = set()
    for tool in request.tools:
        name = str(tool.name or "").strip()
        if name:
            requested.add(name)
    return requested


class AgentRuntime:
    """Runs an agentic loop: model → tool_calls → execute → feed back → repeat."""

    async def run(
        self,
        request: AgentRuntimeRunRequest,
        *,
        model_config=None,
        session: AsyncSession | None = None,
        progress_callback: ProgressCallback | None = None,
        abort_signal: AbortSignal | None = None,
        resume_state_id: str | None = None,
        save_state: bool = True,
    ) -> AgentRuntimeRunResponse:
        """Run the agent loop.
        
        Args:
            request: 运行请求
            model_config: 模型配置
            session: 数据库 session
            progress_callback: 进度回调
            abort_signal: 取消信号
            resume_state_id: 恢复状态 ID（从指定状态继续执行）
            save_state: 是否保存运行时状态（需要 conversation_id）
        """
        model_name = request.model or (model_config.model if model_config else "mock-agent")
        messages = _normalize_messages([message.model_dump() for message in request.messages])
        
        # ── Resume 支持：从保存的状态恢复 ──
        runtime_state_id: str | None = None
        start_step = 0
        conversation_id = getattr(request, "conversation_id", None)
        if resume_state_id and session:
            from app.services.agent_runtime_state_service import get_latest_runtime_state
            saved_state = await get_latest_runtime_state(session, resume_state_id)
            if saved_state and saved_state.status in ("running", "aborted"):
                logger.info(
                    "Agent runtime resuming from state: id=%s step=%d messages=%d",
                    saved_state.id, saved_state.current_step, len(saved_state.messages)
                )
                messages = _normalize_messages(saved_state.messages)
                start_step = saved_state.current_step
                runtime_state_id = saved_state.id
            else:
                logger.info(
                    "Agent runtime resume: no valid state found for %s, starting fresh",
                    resume_state_id
                )

        registry = await load_agent_tool_registry(session=session, workspace_id=request.workspace_id)
        subagent_registry = create_default_subagent_registry()
        requested_tool_names = _resolve_requested_tool_names(request)
        if requested_tool_names:
            registry = registry.filtered(requested_tool_names | DISCOVERY_TOOL_NAMES)
        # 收集所有子智能体内部使用的工具名（主智能体不直接暴露）
        subagent_internal_tools: set[str] = set()
        for agent in subagent_registry.list():
            subagent_internal_tools.update(agent.tools)
        # 主智能体只看到非子智能体内部的工具 + 子智能体委派工具
        upfront_tool_names = get_main_agent_upfront_tool_names(registry)
        openai_tools = [
            tool_schema
            for tool_schema in build_openai_tool_schemas(registry)
            if tool_schema["function"]["name"] not in subagent_internal_tools
            and tool_schema["function"]["name"] in upfront_tool_names
        ]
        visible_subagents = subagent_registry.list()
        if requested_tool_names:
            visible_subagents = [agent for agent in visible_subagents if agent.name in requested_tool_names]
        filtered_subagent_registry = SubAgentRegistry()
        for agent in visible_subagents:
            filtered_subagent_registry.register(agent)
        subagent_registry = filtered_subagent_registry
        subagent_tool_schemas = _build_subagent_tool_schemas(subagent_registry)
        openai_tools.extend(subagent_tool_schemas)
        logger.info(
            "Agent runtime start: workflow=%s model=%s messages=%d tools=%d maxSteps=%d",
            request.workflow_id or "",
            model_name,
            len(messages),
            len(openai_tools),
            request.max_steps,
        )

        # ── 根据执行模式调整执行策略 ──
        execution_mode = request.execution_mode or "function_calling"

        if execution_mode == "react":
            # ReAct 模式：在 system prompt 中注入 Thought/Action/Observation 格式指令
            react_prefix = (
                "\n\n## 执行模式：ReAct\n"
                "请严格按照以下格式交替进行推理和行动：\n"
                "Thought: <你的推理过程，分析当前状态和下一步计划>\n"
                "Action: <调用工具完成操作>\n"
                "Observation: <工具返回的结果>\n"
                "... (可重复多轮 Thought/Action/Observation)\n"
                "Thought: <最终推理，总结所有信息>\n"
                "Final Answer: <最终回答>\n\n"
                "注意：每次调用工具前必须先写 Thought，调用工具后根据 Observation 继续推理。"
            )
            if messages and messages[0].get("role") == "system":
                messages[0]["content"] = messages[0].get("content", "") + react_prefix
            else:
                messages.insert(0, {"role": "system", "content": f"你是一个智能助手。{react_prefix}"})

        elif execution_mode == "plan_and_execute":
            # Plan & Execute 模式：两阶段执行
            # 阶段 1：让 LLM 生成执行计划
            plan_prefix = (
                "\n\n## 执行模式：Plan & Execute\n"
                "请先输出一个 JSON 执行计划，格式如下：\n"
                '```json\n{"steps": ["步骤1描述", "步骤2描述", ...]}\n```\n'
                "然后按照计划逐步执行。每完成一步，输出该步的执行结果。\n"
                "如果某步执行失败，可以调整后续计划。"
            )
            if messages and messages[0].get("role") == "system":
                messages[0]["content"] = messages[0].get("content", "") + plan_prefix
            else:
                messages.insert(0, {"role": "system", "content": f"你是一个智能助手。{plan_prefix}"})

        # ── 多步 tool calling 循环 ──
        all_tool_calls: list[AgentRuntimeToolCall] = []
        all_errors: list[str] = []
        consecutive_failures = 0  # 连续失败计数器，防止无限重试
        total_tokens = {"prompt": 0, "completion": 0, "total": 0}
        last_content = ""
        context_window, context_window_source = _infer_context_window(model_name, model_config)
        max_completion_tokens = _completion_budget(model_config)

        # single_turn 模式：只执行一步
        effective_max_steps = 1 if execution_mode == "single_turn" else request.max_steps

        for step in range(start_step, effective_max_steps):
            # Abort 检查：每步开始前检测取消信号
            if abort_signal and abort_signal.is_aborted:
                logger.info("AgentRuntime run aborted at step %d", step)
                break
            estimated_tokens = _estimate_payload_tokens(messages, openai_tools)
            estimated_total_with_completion = estimated_tokens["total"] + max_completion_tokens
            input_budget = max(0, context_window - max_completion_tokens)
            input_budget_remaining = input_budget - estimated_tokens["total"]
            context_remaining_after_request = context_window - estimated_total_with_completion
            budget_risk = (
                estimated_total_with_completion > context_window
                or (input_budget > 0 and estimated_tokens["total"] > int(input_budget * 0.85))
            )
            token_log_fn = logger.warning if budget_risk else logger.info
            token_log_fn(
                "Agent runtime token budget: workflow=%s step=%d/%d model=%s messages=%d tools=%d "
                "estimatedInputTokens=%d estimatedMessageTokens=%d estimatedToolTokens=%d "
                "maxCompletionTokens=%d contextWindow=%d contextWindowSource=%s "
                "inputBudgetRemaining=%d contextRemainingAfterMaxCompletion=%d risk=%s messageChars=%d toolChars=%d",
                request.workflow_id or "",
                step + 1,
                request.max_steps,
                model_name,
                len(messages),
                len(openai_tools),
                estimated_tokens["total"],
                estimated_tokens["messages"],
                estimated_tokens["tools"],
                max_completion_tokens,
                context_window,
                context_window_source,
                input_budget_remaining,
                context_remaining_after_request,
                budget_risk,
                estimated_tokens["messageChars"],
                estimated_tokens["toolChars"],
            )
            await _emit_progress(progress_callback, {
                "type": "model_step_started",
                "step": step + 1,
                "maxSteps": request.max_steps,
                "workflowId": request.workflow_id,
                "messageCount": len(messages),
                "tokenBudget": {
                    "estimatedInputTokens": estimated_tokens["total"],
                    "maxCompletionTokens": max_completion_tokens,
                    "contextWindow": context_window,
                    "inputBudgetRemaining": input_budget_remaining,
                    "risk": budget_risk,
                },
            })
            logger.info(
                "Agent runtime model step start: workflow=%s step=%d/%d messages=%d",
                request.workflow_id or "",
                step + 1,
                request.max_steps,
                len(messages),
            )
            # 调用模型（带 tools，支持 abort 中断）
            try:
                content, tokens, api_tool_calls, finish_reason = await self._call_model(
                    messages, model_name, model_config, openai_tools, request,
                    abort_signal=abort_signal,
                )
            except AbortError:
                logger.info("AgentRuntime model call aborted at step %d", step + 1)
                break
            last_content = content
            for k in total_tokens:
                total_tokens[k] += tokens.get(k, 0)
            completion_budget_pct = round(tokens.get("completion", 0) * 100 / max_completion_tokens, 2) if max_completion_tokens else 0
            prompt_context_remaining = context_window - tokens.get("prompt", 0) - max_completion_tokens
            logger.info(
                "Agent runtime token usage: workflow=%s step=%d/%d model=%s "
                "promptTokens=%d completionTokens=%d totalTokens=%d cumulativePromptTokens=%d "
                "cumulativeCompletionTokens=%d cumulativeTotalTokens=%d completionBudgetPct=%.2f "
                "contextWindow=%d promptContextRemainingAfterMaxCompletion=%d finishReason=%s",
                request.workflow_id or "",
                step + 1,
                request.max_steps,
                model_name,
                tokens.get("prompt", 0),
                tokens.get("completion", 0),
                tokens.get("total", 0),
                total_tokens["prompt"],
                total_tokens["completion"],
                total_tokens["total"],
                completion_budget_pct,
                context_window,
                prompt_context_remaining,
                finish_reason or "",
            )
            if (finish_reason or "").lower() in {"length", "max_tokens", "max_output_tokens"}:
                logger.warning(
                    "Agent runtime model output stopped by token limit: workflow=%s step=%d/%d model=%s "
                    "finishReason=%s completionTokens=%d maxCompletionTokens=%d. Tool arguments may be incomplete.",
                    request.workflow_id or "",
                    step + 1,
                    request.max_steps,
                    model_name,
                    finish_reason,
                    tokens.get("completion", 0),
                    max_completion_tokens,
                )
            if tokens.get("completion", 0) >= int(max_completion_tokens * 0.9):
                logger.warning(
                    "Agent runtime completion budget nearly exhausted: workflow=%s step=%d/%d model=%s "
                    "completionTokens=%d maxCompletionTokens=%d pct=%.2f toolCalls=%s. "
                    "Tool arguments may be truncated; consider increasing max_tokens or splitting the workflow edit.",
                    request.workflow_id or "",
                    step + 1,
                    request.max_steps,
                    model_name,
                    tokens.get("completion", 0),
                    max_completion_tokens,
                    completion_budget_pct,
                    [call.get("name") for call in (api_tool_calls or [])],
                )
            if tokens.get("prompt", 0) + max_completion_tokens > context_window:
                logger.warning(
                    "Agent runtime context window insufficient: workflow=%s step=%d/%d model=%s "
                    "promptTokens=%d maxCompletionTokens=%d contextWindow=%d overflowTokens=%d. "
                    "The provider may truncate context or reject/clip the request.",
                    request.workflow_id or "",
                    step + 1,
                    request.max_steps,
                    model_name,
                    tokens.get("prompt", 0),
                    max_completion_tokens,
                    context_window,
                    tokens.get("prompt", 0) + max_completion_tokens - context_window,
                )
            logger.info(
                "Agent runtime model step done: workflow=%s step=%d contentLen=%d toolCalls=%s tokens=%s content=%s",
                request.workflow_id or "",
                step + 1,
                len(content or ""),
                [call.get("name") for call in (api_tool_calls or [])],
                tokens,
                safe_log_preview(content),
            )
            await _emit_progress(progress_callback, {
                "type": "model_step_completed",
                "step": step + 1,
                "maxSteps": request.max_steps,
                "workflowId": request.workflow_id,
                "toolCalls": [call.get("name") for call in (api_tool_calls or [])],
                "tokens": tokens,
                "finishReason": finish_reason,
                "tokenBudget": {
                    "estimatedInputTokens": estimated_tokens["total"],
                    "maxCompletionTokens": max_completion_tokens,
                    "contextWindow": context_window,
                    "completionBudgetPct": completion_budget_pct,
                    "cumulativeTokens": dict(total_tokens),
                },
                "contentPreview": safe_log_preview(content, 240),
            })

            # 如果模型返回了 tool_calls，执行它们
            if api_tool_calls:
                # 将 assistant 消息（含 tool_calls）加入 messages
                assistant_msg: dict[str, Any] = {"role": "assistant", "content": content or ""}
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"], ensure_ascii=False)},
                    }
                    for tc in api_tool_calls
                ]
                messages.append(assistant_msg)

                # 定义单个工具执行函数
                async def execute_single_tool(tc: dict[str, Any]) -> tuple[AgentRuntimeToolCall, list[str]]:
                    """执行单个工具并返回结果"""
                    # Abort 检查：每个工具执行前检测取消信号
                    if abort_signal and abort_signal.is_aborted:
                        logger.info("AgentRuntime tool execution aborted")
                        return AgentRuntimeToolCall(name=tc["name"], arguments=tc["arguments"], result={}), ["Tool execution aborted"]

                    name = tc["name"]
                    arguments = tc["arguments"]
                    if request.workflow_id and "workflowId" not in arguments and "workflow_id" not in arguments:
                        arguments["workflowId"] = request.workflow_id
                    if request.workspace_id and "workspaceId" not in arguments and "workspace_id" not in arguments:
                        arguments["workspaceId"] = request.workspace_id

                    logger.info(
                        "Agent runtime tool start: workflow=%s step=%d tool=%s argsChars=%d args=%s",
                        request.workflow_id or "",
                        step + 1,
                        name,
                        len(json.dumps(arguments, ensure_ascii=False, default=str)),
                        safe_log_preview(arguments, 2000),
                    )
                    await _emit_progress(progress_callback, {
                        "type": "tool_started",
                        "step": step + 1,
                        "workflowId": request.workflow_id,
                        "tool": name,
                        "arguments": arguments,
                    })

                    # 子智能体调度：检测是否为子智能体工具
                    subagent_def = subagent_registry.get(name)
                    if subagent_def:
                        if abort_signal and abort_signal.is_aborted:
                            logger.info("AgentRuntime subagent call aborted")
                            return AgentRuntimeToolCall(name=name, arguments=arguments, result={}), ["Subagent call aborted"]

                        # 提取可选的 max_steps 参数（允许主智能体动态调整步数）
                        raw_max_steps = arguments.get("max_steps") or arguments.get("maxSteps")
                        max_steps_override = None
                        if raw_max_steps is not None:
                            try:
                                max_steps_override = max(1, min(50, int(raw_max_steps)))
                            except (ValueError, TypeError):
                                max_steps_override = None

                        sub_result = await run_subagent(
                            subagent_def,
                            arguments.get("task", ""),
                            tool_registry=registry,
                            model_name=model_name,
                            model_config=model_config,
                            workflow_id=request.workflow_id,
                            session=session,
                            progress_callback=progress_callback,
                            abort_signal=abort_signal,
                            max_steps_override=max_steps_override,
                        )
                        # 构建精确续传提示（基于结构化执行报告）
                        continuation_hint = ""
                        report = sub_result.execution_report or {}
                        if sub_result.needs_continuation:
                            continuation_hint = _build_main_agent_continuation_hint(name, report)
                        elif report.get("dagIssues"):
                            issues = report["dagIssues"]
                            continuation_hint = (
                                f"\n\n[验证结果] 子智能体 {name} 已完成编辑，但 DAG 校验发现问题：\n"
                                + "\n".join(f"- {issue}" for issue in issues[:5])
                                + "\n请重新委派子智能体修复这些连线问题。"
                            )

                        result_dict = {
                            "ok": sub_result.ok,
                            "summary": sub_result.content,
                            "needsContinuation": sub_result.needs_continuation,
                            "executionReport": report,
                            "data": {"toolCalls": sub_result.tool_calls},
                            "workflowDiff": {},
                            "errors": sub_result.errors,
                        }
                        # 将子智能体的 token 消耗计入总量
                        for k in total_tokens:
                            total_tokens[k] += sub_result.tokens.get(k, 0)
                        from app.core.agent.tools.registry import AgentToolExecutionResult
                        result = AgentToolExecutionResult(
                            ok=sub_result.ok,
                            summary=sub_result.content + continuation_hint,
                            data={
                                "toolCalls": sub_result.tool_calls,
                                "needsContinuation": sub_result.needs_continuation,
                                "executionReport": report,
                            },
                            errors=sub_result.errors or None,
                        )
                    else:
                        # 传递 dryRun 参数到 edit_workflow 工具
                        if request.dry_run and name == "edit_workflow":
                            arguments["dryRun"] = True
                        result = await registry.execute(name, arguments, session=session)
                        result_dict = result.to_dict()
                        if result.ok and name == "load_tool_detail":
                            loaded_schemas = result.data.get("toolSchemas") if isinstance(result.data, dict) else None
                            if isinstance(loaded_schemas, list):
                                existing_names = {tool["function"]["name"] for tool in openai_tools}
                                for schema in loaded_schemas:
                                    function = schema.get("function") if isinstance(schema, dict) else None
                                    tool_name = function.get("name") if isinstance(function, dict) else None
                                    if tool_name and tool_name not in existing_names and tool_name not in DISCOVERY_TOOL_NAMES:
                                        openai_tools.append(schema)
                                        existing_names.add(tool_name)

                    log_fn = logger.info if result.ok else logger.warning
                    log_fn(
                        "Agent runtime tool done: workflow=%s step=%d tool=%s ok=%s summary=%s result=%s",
                        request.workflow_id or "",
                        step + 1,
                        name,
                        result.ok,
                        safe_log_preview(result.summary),
                        safe_log_preview(result_dict),
                    )
                    await _emit_progress(progress_callback, {
                        "type": "tool_completed",
                        "step": step + 1,
                        "workflowId": request.workflow_id,
                        "tool": name,
                        "ok": result.ok,
                        "summary": result.summary,
                        "errors": result.errors or [],
                    })

                    tool_call = AgentRuntimeToolCall(name=name, arguments=arguments, result=result_dict)
                    errors = []
                    if not result.ok:
                        errors = result.errors or [result.summary]

                    return tool_call, errors

                # 限制并行工具执行数量
                tool_calls_to_execute = api_tool_calls[: request.max_steps - step]
                max_parallel = min(request.max_parallel_tools, len(tool_calls_to_execute))

                if max_parallel > 1:
                    # 并行执行
                    logger.info(
                        "Agent runtime executing %d tools in parallel (max=%d): workflow=%s step=%d",
                        len(tool_calls_to_execute),
                        max_parallel,
                        request.workflow_id or "",
                        step + 1,
                    )
                    semaphore = asyncio.Semaphore(max_parallel)

                    async def execute_with_semaphore(tc: dict[str, Any]):
                        async with semaphore:
                            return await execute_single_tool(tc)

                    # 并行执行所有工具
                    results = await asyncio.gather(
                        *[execute_with_semaphore(tc) for tc in tool_calls_to_execute],
                        return_exceptions=False
                    )

                    # 处理结果
                    for tc, (tool_call, errors) in zip(tool_calls_to_execute, results):
                        all_tool_calls.append(tool_call)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(tool_call.result, ensure_ascii=False),
                        })
                        if errors:
                            all_errors.extend(errors)
                else:
                    # 顺序执行
                    logger.info(
                        "Agent runtime executing %d tools sequentially: workflow=%s step=%d",
                        len(tool_calls_to_execute),
                        request.workflow_id or "",
                        step + 1,
                    )
                    for tc in tool_calls_to_execute:
                        tool_call, errors = await execute_single_tool(tc)
                        all_tool_calls.append(tool_call)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(tool_call.result, ensure_ascii=False),
                        })
                        if errors:
                            all_errors.extend(errors)

                # 连续失败保护：如果本轮所有工具都失败，累计连续失败次数
                step_ok = any(call.result.get("ok") for call in all_tool_calls[-len(tool_calls_to_execute):])
                if step_ok:
                    consecutive_failures = 0
                else:
                    consecutive_failures += 1
                    if consecutive_failures >= 3:
                        logger.warning(
                            "Agent runtime stopping: %d consecutive steps with all tools failing, workflow=%s",
                            consecutive_failures,
                            request.workflow_id or "",
                        )
                        break
            else:
                # 模型没有返回 tool_calls，循环结束
                break

        # ── 构建结果 ──
        was_aborted = abort_signal is not None and abort_signal.is_aborted
        structured = self._extract_structured(last_content)
        if all_tool_calls and "toolCalls" not in structured:
            structured["toolCalls"] = [call.model_dump(by_alias=True) for call in all_tool_calls]

        if was_aborted:
            status = "aborted"
            if abort_signal.reason:
                all_errors.append(f"任务已取消: {abort_signal.reason}")
        elif all_errors:
            status = "failed"
        else:
            status = "succeeded"

        summary = last_content.strip() or self._fallback_content(all_tool_calls, all_errors)
        if was_aborted and not summary:
            summary = "任务已被取消"

        logger.info(
            "Agent runtime finished: workflow=%s status=%s toolCalls=%d errors=%d tokens=%s summary=%s",
            request.workflow_id or "",
            status,
            len(all_tool_calls),
            len(all_errors),
            total_tokens,
            safe_log_preview(summary),
        )
        await _emit_progress(progress_callback, {
            "type": "runtime_completed",
            "workflowId": request.workflow_id,
            "status": status,
            "toolCallCount": len(all_tool_calls),
            "errorCount": len(all_errors),
            "tokens": total_tokens,
        })

        # ── 保存/更新 runtime 状态（用于 resume）──
        if save_state and conversation_id and session:
            from app.services.agent_runtime_state_service import (
                save_runtime_state,
                update_runtime_state,
                cleanup_old_states,
            )
            try:
                error_msg = all_errors[-1] if all_errors else None
                if runtime_state_id:
                    # 更新已有状态
                    await update_runtime_state(
                        session,
                        state_id=runtime_state_id,
                        messages=messages,
                        current_step=step + 1,
                        status=status,
                        error_message=error_msg,
                    )
                else:
                    # 创建新状态
                    state_info = await save_runtime_state(
                        session,
                        conversation_id=conversation_id,
                        messages=messages,
                        current_step=step + 1,
                        status=status,
                        workflow_id=request.workflow_id,
                        error_message=error_msg,
                        extra={
                            "tool_call_count": len(all_tool_calls),
                            "total_tokens": total_tokens,
                        },
                    )
                    runtime_state_id = state_info["id"]
                # 清理旧状态，只保留最新 3 个
                await cleanup_old_states(session, conversation_id, keep_count=3)
            except Exception as e:
                logger.warning("Failed to save runtime state: %s", e)

        return AgentRuntimeRunResponse(
            content=summary,
            status=status,
            model=model_name,
            tokens=total_tokens,
            toolCalls=all_tool_calls,
            structured=structured,
            errors=all_errors,
        )

    async def _call_model(
        self,
        messages: list[dict],
        model_name: str,
        model_config,
        tools: list[dict] | None = None,
        request: AgentRuntimeRunRequest | None = None,
        abort_signal: AbortSignal | None = None,
    ) -> tuple[str, dict[str, int], list[dict] | None, str | None]:
        """调用模型，返回 (content, tokens, tool_calls, finish_reason)。

        当 abort_signal 存在时，通过后台 task + 轮询检测实现可中断的模型调用，
        避免 HTTP read timeout（最长 300s）阻塞取消响应。
        """
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            provider = create_provider(
                model_config.provider_id,
                model_config.base_url,
                model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            response = await self._abortable_chat(
                lambda: provider.chat_completion(
                    model=model_name,
                    messages=messages,
                    temperature=model_config.temperature,
                    max_tokens=model_config.max_tokens,
                    tools=tools,
                    response_format=request.response_format if request else None,
                    reasoning_effort=request.reasoning_effort if request else None,
                    verbosity=request.verbosity if request else None,
                    thinking_level=request.thinking_level if request else None,
                    previous_interaction_id=request.previous_interaction_id if request else None,
                ),
                abort_signal=abort_signal,
                model_name=model_name,
            )
            return response.text, {
                "prompt": response.input_tokens,
                "completion": response.output_tokens,
                "total": response.input_tokens + response.output_tokens,
            }, response.tool_calls, response.finish_reason

        provider = create_provider("mock", "local://mock", "")
        response = await provider.chat_completion(
            model=model_name,
            messages=messages,
            response_format=request.response_format if request else None,
            reasoning_effort=request.reasoning_effort if request else None,
            verbosity=request.verbosity if request else None,
            thinking_level=request.thinking_level if request else None,
            previous_interaction_id=request.previous_interaction_id if request else None,
        )
        return response.text, {
            "prompt": response.input_tokens,
            "completion": response.output_tokens,
            "total": response.input_tokens + response.output_tokens,
        }, response.tool_calls, response.finish_reason

    async def _abortable_chat(
        self,
        chat_coro_factory,
        *,
        abort_signal: AbortSignal | None = None,
        model_name: str = "",
        poll_interval: float = 1.0,
    ):
        """将模型调用包装为后台 task，轮询检测 abort signal。

        如果 abort 触发，立即 cancel 后台 task（中断 HTTP 请求），然后抛出 AbortError。
        如果不传 abort_signal，直接 await 调用。
        """
        if not abort_signal:
            return await chat_coro_factory()

        task = asyncio.ensure_future(chat_coro_factory())
        try:
            while not task.done():
                done, _ = await asyncio.wait({task}, timeout=poll_interval)
                if done:
                    break
                if abort_signal.is_aborted:
                    logger.info("Aborting model call: model=%s reason=%s", model_name, abort_signal.reason)
                    task.cancel()
                    try:
                        await task
                    except (asyncio.CancelledError, Exception):
                        pass
                    raise AbortError(reason=abort_signal.reason, context=f"model_call:{model_name}")
            return task.result()
        except asyncio.CancelledError:
            if not task.done():
                task.cancel()
            raise

    def _extract_structured(self, content: str) -> dict[str, Any]:
        parsed = self._extract_json(content)
        return parsed if isinstance(parsed, dict) else {}

    def _extract_json(self, content: str) -> Any | None:
        stripped = content.strip()
        if not stripped:
            return None
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None

    def _fallback_content(self, tool_calls: list[AgentRuntimeToolCall], errors: list[str]) -> str:
        if errors:
            return errors[0]
        if not tool_calls:
            return "Agent run completed."
        names = ", ".join(call.name for call in tool_calls)
        return f"Agent executed tools: {names}"
