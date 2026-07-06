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
from pydantic import Field

from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.model import BaseSchema

logger = get_logger("agent.subagent")
SUBAGENT_DISCOVERY_TOOL_NAMES = {"search_tools", "load_tool_detail"}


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
    needs_continuation: bool = False  # 步数耗尽但任务未完成，建议主智能体续传
    execution_report: dict[str, Any] = field(default_factory=dict)  # 结构化执行报告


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
    max_steps_override: int | None = None,
) -> SubAgentResult:
    """运行子智能体：独立 LLM 调用循环 + 工具执行。

    max_steps_override: 如果提供，覆盖 definition.max_steps（上限 30）
    """
    span_id = f"sub-{uuid.uuid4().hex[:12]}"
    span_start = time.time()

    # 确定实际使用的 max_steps
    effective_max_steps = max_steps_override if max_steps_override else definition.max_steps

    logger.info(
        "Sub-agent spanStart: spanId=%s name=%s task=%s tools=%s maxSteps=%d",
        span_id,
        definition.name,
        safe_log_preview(task, 200),
        definition.tools,
        effective_max_steps,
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
    model_finished_naturally = False  # True = 模型主动结束（无工具调用）

    for step in range(effective_max_steps):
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
            effective_max_steps,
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
            "maxSteps": effective_max_steps,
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

                if tool_name == "search_tools":
                    result = _search_subagent_tools(definition, tool_registry, arguments)
                elif tool_name == "load_tool_detail":
                    result = _load_subagent_tool_detail(definition, tool_registry, arguments)
                else:
                    result = await tool_registry.execute(tool_name, arguments, session=session)
                result_dict = result.to_dict()
                tool_duration_ms = int((time.time() - tool_start) * 1000)

                if result.ok and tool_name == "load_tool_detail":
                    loaded_schemas = result.data.get("toolSchemas") if isinstance(result.data, dict) else None
                    if isinstance(loaded_schemas, list):
                        existing_names = {tool["function"]["name"] for tool in sub_tools}
                        for schema in loaded_schemas:
                            function = schema.get("function") if isinstance(schema, dict) else None
                            loaded_name = function.get("name") if isinstance(function, dict) else None
                            if loaded_name and loaded_name not in existing_names and loaded_name not in SUBAGENT_DISCOVERY_TOOL_NAMES:
                                sub_tools.append(schema)
                                existing_names.add(loaded_name)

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
                    # 查询类工具的错误是非致命的（LLM 会看到错误信息并自动恢复），不计入 all_errors
                    _QUERY_TOOLS = {
                        "get_block_type_metadata", "search_nodes", "get_workflow",
                        "list_nodes", "get_node_upstream_references", "get_workflow_run_options",
                    }
                    if tool_name not in _QUERY_TOOLS:
                        all_errors.extend(result.errors or [result.summary])
        else:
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
        all_tool_calls, definition.name, workflow_id, ok, needs_continuation, all_errors,
    )

    # ── 自动 validate：workflow 子智能体完成 edit 后校验 DAG ─────
    if definition.name == "workflow" and not aborted and "edit_workflow" in definition.tools:
        validation_result = await _auto_validate_workflow(
            tool_registry, workflow_id, session,
        )
        if validation_result:
            execution_report["dagValidation"] = validation_result
            if not validation_result.get("ok"):
                execution_report["dagIssues"] = validation_result.get("issues", [])

    # ── 构建续传提示（基于结构化报告）───────────────────────────
    content = last_content or ""
    continuation_hint = ""
    if needs_continuation:
        continuation_hint = _build_continuation_hint(execution_report, effective_max_steps)
    elif execution_report.get("dagIssues"):
        # 即使不需要续传，如果 DAG 有问题也要告知
        issues = execution_report["dagIssues"]
        continuation_hint = (
            f"\n\n⚠ DAG 校验发现问题，请修复：\n"
            + "\n".join(f"- {issue}" for issue in issues[:5])
            + "\n请重新委派 workflow 子智能体修复这些连线问题。"
        )
    if continuation_hint:
        content = content + continuation_hint if content else continuation_hint

    logger.info(
        "Sub-agent spanEnd: spanId=%s name=%s ok=%s needsContinuation=%s toolCalls=%d errors=%d tokens=%s durationMs=%d",
        span_id,
        definition.name,
        ok,
        needs_continuation,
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
        "needsContinuation": needs_continuation,
        "toolCallCount": len(all_tool_calls),
        "errorCount": len(all_errors),
        "tokens": total_tokens,
        "durationMs": span_duration_ms,
        "executionReport": execution_report,
    })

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
                skipped.append({
                    "tool": name,
                    "type": skip.get("type", ""),
                    "reason": skip.get("reason", ""),
                })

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
                lines.append(f"  ✓ {tool}: {s.get('operations', 0)} 个操作，{s.get('nodeCount', 0)} 节点/{s.get('edgeCount', 0)} 连线")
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
    tool_registry: AgentToolRegistry,
    workflow_id: str | None,
    session: AsyncSession | None,
) -> dict[str, Any] | None:
    """自动调用 edit_workflow 的 validate 操作校验 DAG。

    只在 workflow 子智能体完成编辑后调用，结果合并到执行报告中。
    """
    if not workflow_id:
        return None

    try:
        result = await tool_registry.execute("edit_workflow", {
            "workflowId": workflow_id,
            "operations": [{"operation_type": "validate", "block_id": "validate"}],
        }, session=session)
        data = result.data or {}
        dag_errors = data.get("dagValidationErrors", [])
        lint = data.get("lint", {})
        issues: list[str] = []
        for err in dag_errors:
            if isinstance(err, dict):
                issues.append(err.get("error", str(err)))
            else:
                issues.append(str(err))
        if lint.get("hasIssues"):
            for key in ("orphanBlocks", "deadEndBlocks", "danglingEdges", "invalidReferences"):
                items = lint.get(key, [])
                if items:
                    names = ", ".join(
                        (b.get("blockName") or b.get("blockId") if isinstance(b, dict) else str(b))
                        for b in items
                    )
                    issues.append(f"lint.{key}: {names}")
        return {
            "ok": result.ok and not dag_errors and not lint.get("hasIssues"),
            "issues": issues,
            "lint": lint,
        }
    except Exception as exc:
        logger.warning("Auto-validate failed: %s", exc)
        return {"ok": False, "issues": [f"validate 调用失败: {exc}"], "lint": {}}


def _build_subagent_tools(
    definition: SubAgentDefinition,
    tool_registry: AgentToolRegistry,
) -> list[dict[str, Any]]:
    """从 tool registry 中筛选子智能体可用工具，生成 OpenAI tools schema。

    使用 flatten_json_schema 递归解析 $ref/$defs，确保所有模型
    （包括弱工具调用模型）都能正确理解参数结构。
    """
    return _build_subagent_discovery_tools(definition, tool_registry)

    from app.core.agent.copilot_payload import flatten_json_schema

    tools = _build_subagent_discovery_tools(definition, tool_registry)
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


def _build_subagent_discovery_tools(
    definition: SubAgentDefinition,
    tool_registry: AgentToolRegistry,
) -> list[dict[str, Any]]:
    from app.core.agent.copilot_payload import build_openai_tool_schema
    from app.core.agent.tools.discovery import LoadToolDetailInput, SearchToolsInput
    from pydantic import create_model

    allowed_tools = [name for name in definition.tools if tool_registry.get(name)]
    catalog: list[dict[str, Any]] = []
    for tool_name in allowed_tools:
        tool_def = tool_registry.get(tool_name)
        if not tool_def:
            continue
        catalog.append({
            "name": tool_def.name,
            "title": tool_def.title,
            "description": tool_def.description,
            "category": tool_def.category,
            "service": tool_def.service or tool_def.category,
            "deferLoading": True,
        })

    search_model = SearchToolsInput
    load_model = LoadToolDetailInput

    search_tool = create_model("_SubagentSearchTool", __base__=search_model)
    load_tool = create_model("_SubagentLoadToolDetail", __base__=load_model)

    return [
        build_openai_tool_schema(type("ToolLike", (), {
            "name": "search_tools",
            "description": (
                "Search this subagent's internal tools by keyword. "
                "Use before loading a tool's full schema."
            ),
            "input_model": search_tool,
            "input_schema_override": search_tool.model_json_schema(),
        })()),
        build_openai_tool_schema(type("ToolLike", (), {
            "name": "load_tool_detail",
            "description": (
                "Load full parameter schemas for this subagent's internal tools by exact tool name."
            ),
            "input_model": load_tool,
            "input_schema_override": load_tool.model_json_schema(),
        })()),
    ]


def _search_subagent_tools(
    definition: SubAgentDefinition,
    tool_registry: AgentToolRegistry,
    payload: dict[str, Any],
) -> AgentToolExecutionResult:
    query = str(payload.get("query") or "").strip().lower()
    category = str(payload.get("category") or "").strip().lower()
    service = str(payload.get("service") or "").strip().lower()
    max_results = int(payload.get("maxResults", payload.get("max_results", 20)) or 20)
    results: list[dict[str, Any]] = []
    for tool_name in definition.tools:
        tool_def = tool_registry.get(tool_name)
        if not tool_def:
            continue
        if category and (tool_def.category or "").lower() != category:
            continue
        tool_service = (tool_def.service or tool_def.category or "").lower()
        if service and tool_service != service:
            continue
        haystack = " ".join([
            tool_def.name,
            tool_def.title,
            tool_def.description,
            tool_def.category,
            tool_def.service or "",
        ]).lower()
        if query and query not in haystack:
            continue
        results.append({
            "name": tool_def.name,
            "title": tool_def.title,
            "description": tool_def.description,
            "category": tool_def.category,
            "service": tool_def.service or tool_def.category,
            "deferLoading": True,
        })
        if len(results) >= max_results:
            break
    note = (
        "Call load_tool_detail with exact toolNames before invoking an internal tool."
        if results
        else "No matching tools found."
    )
    return AgentToolExecutionResult(
        ok=True,
        summary=f"Found {len(results)} internal tool(s). {note}",
        data={"tools": results, "count": len(results), "note": note},
    )


def _load_subagent_tool_detail(
    definition: SubAgentDefinition,
    tool_registry: AgentToolRegistry,
    payload: dict[str, Any],
) -> AgentToolExecutionResult:
    from app.core.agent.copilot_payload import build_openai_tool_schema, flatten_json_schema

    requested_names = payload.get("toolNames", payload.get("tool_names", [])) or []
    loaded_names: list[str] = []
    missing: list[str] = []
    tool_schemas: list[dict[str, Any]] = []
    catalog_items: list[dict[str, Any]] = []

    for item in requested_names:
        tool_name = str(item or "").strip()
        if not tool_name or tool_name not in definition.tools:
            if tool_name:
                missing.append(tool_name)
            continue
        tool_def = tool_registry.get(tool_name)
        if not tool_def:
            missing.append(tool_name)
            continue
        schema = flatten_json_schema(tool_def.input_model.model_json_schema())
        schema.pop("title", None)
        props = dict(schema.get("properties") or {})
        req = list(schema.get("required") or [])
        for key in ("workflow_id", "workflowId", "dry_run", "dryRun"):
            props.pop(key, None)
            if key in req:
                req.remove(key)
        cleaned = {"type": "object", "properties": props}
        if req:
            cleaned["required"] = req
        tool_schemas.append({
            "type": "function",
            "function": {
                "name": tool_def.name,
                "description": tool_def.description,
                "parameters": cleaned,
            },
        })
        catalog_items.append({
            "name": tool_def.name,
            "title": tool_def.title,
            "description": tool_def.description,
            "category": tool_def.category,
            "service": tool_def.service or tool_def.category,
            "inputSchema": cleaned,
            "deferLoading": True,
            "executeLocally": tool_def.execute_locally,
            "params": dict(tool_def.params or {}),
            "oauth": dict(tool_def.oauth or {}) if tool_def.oauth else None,
            "exposed": tool_def.exposed,
        })
        loaded_names.append(tool_def.name)

    summary = f"Loaded {len(loaded_names)} internal tool(s): {', '.join(loaded_names)}"
    if missing:
        summary += f". Missing: {', '.join(missing)}"
    return AgentToolExecutionResult(
        ok=True,
        summary=summary,
        data={
            "tools": catalog_items,
            "toolSchemas": tool_schemas,
            "loadedNames": loaded_names,
            "missing": missing,
        },
    )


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

