"""Native supervisor tools backed by isolated, first-class native subagents."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.abort import AbortError
from app.core.agent.acceptance import validate_native_delegate_result
from app.core.agent.engine import HostTool, request_approval
from app.core.agent.framework.contracts import AgentDefinition
from app.core.agent.framework.host_tools import digest, get_host
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry
from app.libs.logging import get_logger

logger = get_logger("agent.native_subagents")


class NativeSubAgentInput(BaseModel):
    task: str = Field(min_length=1, description="Bounded task for this specialist")
    # 委派步数预测（v1 行为回归）：主智能体预测该子任务所需模型步数。
    # 非法值在 execute 里按 Legacy 语义回落默认预算，schema 层不做范围拦截。
    max_steps: int | None = Field(
        default=None,
        description="预计该子任务所需模型步数（1~50）。仅用于收紧子代理默认预算，不会放宽。",
    )


@dataclass(frozen=True)
class NativeSubAgentSpec:
    definition: AgentDefinition
    description: str
    tools: tuple[AgentToolDefinition, ...]
    concurrency_mode: str


def build_native_subagent_specs(
    definitions: Sequence[SubAgentDefinition],
    registry: AgentToolRegistry,
) -> tuple[NativeSubAgentSpec, ...]:
    """Compile existing first-level Profile specialists without widening tool scope."""
    specs = []
    for definition in definitions:
        tools = []
        for name in definition.tools:
            tool = registry.get(name)
            if tool is None:
                raise ValueError(f"Native subagent tool is not registered: {definition.name}.{name}")
            tools.append(tool)
        specs.append(
            NativeSubAgentSpec(
                definition=AgentDefinition(
                    name=definition.name,
                    system_prompt=definition.system_prompt,
                    tools=tuple(definition.tools),
                    max_steps=min(definition.max_steps, 20),
                    execution_mode="react",
                ),
                description=definition.description,
                tools=tuple(tools),
                concurrency_mode=definition.concurrency_mode,
            )
        )
    return tuple(specs)


def _subagent_failure_payload(name: str, *, reason: str, summary: str) -> str:
    """Child failure as a structured tool result so the supervisor can conclude.

    预算耗尽/子代理内部失败不应炸掉父图：v2 的原生运行时步数护栏（max_steps）是
    正确的止损，但异常沿 ToolNode 冒泡会把整条对话流打断。把失败转成
    ok=false 的工具结果，让父模型基于已有信息收尾，与旧版（v1 无预算护栏）
    的"对话总能出答案"体验对齐，同时保留预算上限本身。
    """
    return json.dumps(
        {"ok": False, "subagent": name, "reason": reason, "summary": summary},
        ensure_ascii=False,
    )


def _child_error_summary(exc: BaseException) -> str:
    text = str(exc).strip() or type(exc).__name__
    if "budget exhausted" in text:
        return f"子代理步数预算已用尽，未能完成该任务（{text}）"
    return f"子代理执行失败：{text[:300]}"


def adapt_native_subagent(spec: NativeSubAgentSpec, runtime) -> HostTool:
    """Expose one isolated Native subagent as a supervisor-owned tool."""

    # Actor 并发契约的执行者（多 Agent Actor 架构 §2）：serial（有副作用）子代理在 supervisor
    # 并发委派下强制串行（per-spec 锁），read_only 允许并行。此前该字段只有
    # 声明没有执行者——mailbox 受控并发是架构承诺（多 Agent Actor 架构 §2），
    # 缺执行者即缺口（2026-11-18 架构对账实测暴露）。
    serial_lock = asyncio.Lock() if spec.concurrency_mode == "serial" else None

    async def execute(payload: dict[str, Any], scope) -> str:
        qianzhi_call_id = scope.tool_call_id
        host = get_host()
        task = str(payload.get("task") or "")
        # 入参契约与 schema 同源：少一个必填字段应该在进入子代理之前就失败，
        # 而不是让子代理拿着空任务跑一轮。
        task = NativeSubAgentInput(task=task).task
        # 委派步数预测：钳位语义照抄 Legacy（runtime.py 钳 1~50，非法值回落
        # 默认预算；"只能收紧"的 min 在 _resolve_step_budget 单点收口）。
        raw_max_steps = payload.get("max_steps")
        step_budget_override = None
        if raw_max_steps is not None:
            try:
                step_budget_override = max(1, min(50, int(raw_max_steps)))
            except (ValueError, TypeError):
                step_budget_override = None
        if spec.definition.name not in host.definition.tools:
            raise PermissionError(f"Subagent outside definition scope: {spec.definition.name}")
        child_context = replace(
            host.context,
            thread_scope_id=digest(
                ["qianzhi-native-subagent-v1", host.thread_id, qianzhi_call_id, spec.definition.name, task]
            ),
            step_budget_override=step_budget_override,
        )
        async def _run_delegate():
            result = None
            try:
                result = await runtime.current_result(context=child_context)
                if result is None:
                    result = await runtime.run([{"role": "user", "content": task}], context=child_context)
            except (PermissionError, AbortError, asyncio.CancelledError):
                # 越权/用户主动中断是必须向上传播的信号，不能被降级吞掉。
                raise
            except Exception as exc:
                return _subagent_failure_payload(
                    spec.definition.name, reason="subagent_failed", summary=_child_error_summary(exc)
                )
            return result

        if serial_lock is not None:
            async with serial_lock:
                result = await _run_delegate()
        else:
            result = await _run_delegate()
        pending = result.interrupts
        if pending:
            approvals = []
            child_keys = []
            for item in pending:
                value = item.value if isinstance(getattr(item, "value", None), dict) else {}
                if value.get("kind") != "qianzhi_tool_approval" or not value.get("approval_key"):
                    raise RuntimeError("Native subagent returned unsupported interrupt")
                child_keys.append(str(value["approval_key"]))
                approvals.append(
                    {
                        "tool": str(value.get("tool") or ""),
                        "arguments": dict(value.get("arguments") or {}),
                    }
                )
            aggregate_key = digest(
                [host.thread_id, host.binding, qianzhi_call_id, spec.definition.name, task, sorted(child_keys)]
            )
            await host.emit(
                "approval",
                "required",
                "waiting_approval",
                name=spec.definition.name,
                detail={"call_id": qianzhi_call_id, "nested_count": len(approvals)},
            )
            decision = request_approval(
                {
                    "kind": "qianzhi_tool_approval",
                    "tool": spec.definition.name,
                    "arguments": {"task": task},
                    "call_id": qianzhi_call_id,
                    "approval_key": aggregate_key,
                    "nested_approvals": approvals,
                }
            )
            if not isinstance(decision, dict) or decision.get("approval_key") != aggregate_key:
                raise PermissionError("Subagent approval no longer matches the pending child calls")
            child_decision = str(decision.get("decision") or "")
            if child_decision not in {"approve", "reject"}:
                raise PermissionError("Unsupported subagent approval decision")
            feedback = str(decision.get("feedback") or "")
            try:
                result = await runtime.resume(
                    {
                        item.id: {
                            "decision": child_decision,
                            "feedback": feedback,
                        }
                        for item in pending
                    },
                    context=child_context,
                )
            except (PermissionError, AbortError, asyncio.CancelledError):
                raise
            except Exception as exc:
                return _subagent_failure_payload(
                    spec.definition.name, reason="subagent_failed", summary=_child_error_summary(exc)
                )
        if result is None:
            raise RuntimeError("Native subagent did not produce a result")
        if result.stop_reason == "budget_exhausted":
            # 预算耗尽按「未完成但未失败」上报：已产出的内容有效，不能丢；
            # 但必须显式告诉父代理可以续，否则父代理会当成子任务已闭合。
            # 这与旧链路的 needsContinuation 是同一语义。
            partial = str(result.content or "").strip()
            return json.dumps(
                {
                    "ok": False,
                    "subagent": spec.definition.name,
                    "reason": "budget_exhausted",
                    "needs_continuation": True,
                    "summary": partial[:2000] or "子代理步数预算耗尽，尚未产出结论",
                },
                ensure_ascii=False,
            )
        if result.status != "succeeded":
            # aborted/failed 等状态同样降级为 ok=false 工具结果；中断审批流
            # 已在上面的 interrupt 分支处理，不会走到这里。
            partial = str(result.content or "").strip()
            return _subagent_failure_payload(
                spec.definition.name,
                reason=f"subagent_{result.status}",
                summary=partial[:500] if partial else "子代理未产出结果（可能已达到步数预算上限）",
            )
        success_payload = json.dumps(
            {"ok": True, "summary": result.content, "subagent": spec.definition.name},
            ensure_ascii=False,
        )
        # 19/FR-6 验证型护栏：委派结果硬门禁——"自信的错误"在此被拦成
        # ok=false 回执（带 reason），supervisor 可重试委派或换路径，而不是
        # 把疑似坏结果当证据归拢给用户。
        gate = validate_native_delegate_result(spec.definition.name, success_payload)
        if not gate.passed:
            logger.warning(
                "native delegate hard gate rejected result: subagent=%s errors=%s",
                spec.definition.name, gate.errors,
            )
            return _subagent_failure_payload(
                spec.definition.name,
                reason="delegate_gate_rejected",
                summary=f"{'; '.join(gate.errors)}｜子代理产出片段：{str(result.content or '')[:300]}",
            )
        return success_payload

    return HostTool(
        name=spec.definition.name,
        description=spec.description,
        args_schema=NativeSubAgentInput,
        coroutine=execute,
    )
