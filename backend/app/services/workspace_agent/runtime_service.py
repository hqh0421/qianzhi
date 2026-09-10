"""Runtime wrapper for the workspace super-agent entrypoint."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.agent.abort import AbortError, AbortSignal
from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.core.agent.postgres_persistence import (
    AgentCapacityExceededError,
    RunAlreadyActiveError,
    RunLeaseLostError,
)
from app.core.agent.prompt_policies import is_subagent_clarification_request
from app.core.agent.runtime import (
    AgentRuntime,
    _attach_integration_tools_to_workflow_subagent,
    _attach_workflow_tools_to_subagent,
    _collect_citations_from_tool_calls,
)
from app.core.agent.subagent import run_subagent
from app.core.agent.subagent_strategy import resolve_subagent_execution_strategy
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.agent_runtime import (
    AgentRuntimeMessage,
    AgentRuntimeRunRequest,
    AgentRuntimeRunResponse,
    AgentRuntimeToolCall,
)
from app.services.workspace_agent.route_models import WorkspaceAgentRouteDecision
from app.services.workspace_agent.routing_service import route_workspace_agent_request
from app.services.workspace_agent.step_budget import resolve_workspace_agent_max_steps
from app.services.workspace_agent.tool_policy import build_workspace_agent_tool_configs

logger = get_logger("service.workspace_agent.runtime")


async def _emit_route_progress(progress_callback, event: dict[str, Any]) -> None:
    if progress_callback is None:
        return
    result = progress_callback(event)
    if result is not None:
        await result


def _aborted_response(signal: AbortSignal, model_config: Any | None) -> AgentRuntimeRunResponse:
    reason = signal.reason or "cancelled"
    content = "任务已超过系统执行时限，请缩小任务范围后重试。" if reason == "deadline_exceeded" else "任务已被取消。"
    return AgentRuntimeRunResponse(
        content=content,
        status="aborted",
        model=getattr(model_config, "model", "") or "unknown",
        tokens={"prompt": 0, "completion": 0, "total": 0},
        errors=[reason],
    )


def _runtime_rejected_response(reason: str, model_config: Any | None) -> AgentRuntimeRunResponse:
    messages = {
        "agent_capacity_exceeded": "当前智能体任务较多，请稍后重试。",
        "run_already_active": "当前会话已有任务正在执行，请等待完成后重试。",
        "run_lease_lost": "任务执行权已失效，为避免重复操作，本轮已停止。请确认结果后重试。",
    }
    return AgentRuntimeRunResponse(
        content=messages[reason],
        status="failed",
        model=getattr(model_config, "model", "") or "unknown",
        tokens={"prompt": 0, "completion": 0, "total": 0},
        errors=[reason],
    )


def _nested_runtime_tool_calls(tool_calls: list[dict[str, Any]]) -> list[AgentRuntimeToolCall]:
    return [
        AgentRuntimeToolCall(
            name=str(item.get("name") or ""),
            arguments=dict(item.get("arguments") or {}),
            result=dict(item.get("result") or {}),
        )
        for item in tool_calls
        if item.get("name")
    ]


async def _run_specialist_fast_path(
    *,
    decision: WorkspaceAgentRouteDecision,
    task: str,
    workspace_id: str | None,
    model_config: Any | None,
    session: AsyncSession | None,
    trusted_actor_id: str | None,
    progress_callback,
    abort_signal: AbortSignal | None,
) -> tuple[AgentRuntimeRunResponse | None, dict[str, Any]]:
    target = decision.target_agent
    subagent_registry = create_default_subagent_registry()
    definition = subagent_registry.get(target or "")
    if definition is None:
        return None, {"escalationReason": "specialist_not_found"}

    full_registry = await load_agent_tool_registry(
        session=session,
        workspace_id=workspace_id,
        actor_user_id=trusted_actor_id,
    )
    _attach_workflow_tools_to_subagent(full_registry, subagent_registry)
    _attach_integration_tools_to_workflow_subagent(full_registry, subagent_registry)
    definition = subagent_registry.get(target or "")
    if definition is None:
        return None, {"escalationReason": "specialist_not_found"}
    child_registry = full_registry.filtered(set(definition.tools))
    model_name = model_config.model if model_config else "mock-agent"
    try:
        sub_result = await run_subagent(
            definition,
            task,
            tool_registry=child_registry,
            model_name=model_name,
            model_config=model_config,
            workspace_id=workspace_id,
            session=session,
            progress_callback=progress_callback,
            abort_signal=abort_signal,
            approval_mode="risk_only",
        )
    except AbortError:
        if abort_signal is None:
            raise
        return _aborted_response(abort_signal, model_config), {"deadlineOrCancellation": True}
    nested_calls = _nested_runtime_tool_calls(sub_result.tool_calls)
    citations = _collect_citations_from_tool_calls(nested_calls)
    evidence_specialist = target in {"knowledge", "research"}
    clarification_required = is_subagent_clarification_request(sub_result.content)
    needs_review = (
        evidence_specialist
        or clarification_required
        or not sub_result.ok
        or sub_result.needs_continuation
        or sub_result.approval_required
        or not sub_result.content.strip()
        or (evidence_specialist and not citations)
    )
    route_meta = {
        "executionMode": decision.execution_mode,
        "targetAgent": target,
        "reason": decision.reason,
        "confidence": decision.confidence,
        "fastPath": True,
        "needsSupervisorReview": needs_review,
        "clarificationRequired": clarification_required,
    }
    top_level_call = AgentRuntimeToolCall(
        name=target or "specialist",
        arguments={"task": task},
        result={
            "ok": sub_result.ok,
            "summary": sub_result.content,
            "needsContinuation": sub_result.needs_continuation,
            "executionReport": sub_result.execution_report,
            "data": {"toolCalls": sub_result.tool_calls},
            "errors": sub_result.errors,
        },
    )
    if needs_review:
        return None, {
            **route_meta,
            "specialistContent": sub_result.content,
            "specialistToolCall": top_level_call,
            "specialistCitations": citations,
            "specialistTokens": sub_result.tokens,
            "escalationReason": (
                "clarification_required"
                if clarification_required
                else (
                    "approval_required"
                    if sub_result.approval_required
                    else (
                        "specialist_requires_supervisor_review"
                        if target in {"knowledge", "research"}
                        else "specialist_result_incomplete"
                    )
                )
            ),
        }
    return (
        AgentRuntimeRunResponse(
            content=sub_result.content,
            status="succeeded",
            model=model_name,
            tokens=sub_result.tokens,
            toolCalls=[top_level_call],
            citations=citations,
            structured={"routeDecision": route_meta},
            errors=[],
        ),
        route_meta,
    )


async def run_workspace_agent_runtime(
    *,
    workspace_id: str | None,
    workflow_id: str | None = None,
    conversation_id: str | None,
    system_prompt: str,
    history_messages: list[AgentRuntimeMessage],
    user_message: str,
    max_steps: int,
    model_config: Any | None = None,
    session: AsyncSession | None = None,
    progress_callback=None,
    abort_signal: AbortSignal | None = None,
    approval_mode: str = "risk_only",
    approved_tool_call_keys: set[str] | None = None,
    approval_id: str | None = None,
    approval_decision: str | None = None,
    approval_feedback: str | None = None,
    routing_prompt: str | None = None,
    has_attachments: bool = False,
    has_resource_refs: bool = False,
    trusted_actor_id: str | None = None,
) -> AgentRuntimeRunResponse:
    abort_signal = abort_signal or AbortSignal()
    abort_signal.set_deadline(settings.agent_run_timeout_seconds)
    decision = route_workspace_agent_request(
        routing_prompt if routing_prompt is not None else user_message,
        has_attachments=has_attachments,
        has_resource_refs=has_resource_refs,
        has_history=bool(history_messages),
        approval_resume=bool(approval_id),
    )
    await _emit_route_progress(
        progress_callback,
        {
            "type": "route_decided",
            "executionMode": decision.execution_mode,
            "targetAgent": decision.target_agent,
            "reason": decision.reason,
            "confidence": decision.confidence,
        },
    )
    specialist_meta: dict[str, Any] = {}
    if decision.execution_mode == "specialist":
        fast_response, specialist_meta = await _run_specialist_fast_path(
            decision=decision,
            task=user_message,
            workspace_id=workspace_id,
            model_config=model_config,
            session=session,
            trusted_actor_id=trusted_actor_id,
            progress_callback=progress_callback,
            abort_signal=abort_signal,
        )
        if fast_response is not None:
            return fast_response
        await _emit_route_progress(
            progress_callback,
            {
                "type": "route_escalated",
                "from": decision.target_agent,
                "to": "supervisor",
                "reason": specialist_meta.get("escalationReason"),
            },
        )
        specialist_content = str(specialist_meta.get("specialistContent") or "").strip()
        if specialist_content:
            review_instruction = (
                "子智能体已暂停且未执行变更。请直接向用户提出其中的待确认问题；"
                "确认前不得再次委派或执行。"
                if specialist_meta.get("escalationReason") == "clarification_required"
                else "请审核该结果的证据完整性；若证据不足可再次委派，否则直接整合回答。"
            )
            user_message = (
                f"{user_message}\n\n"
                f"[{decision.target_agent} 子智能体预执行结果]\n{specialist_content}\n\n"
                f"{review_instruction}"
            )

    effective_max_steps = resolve_workspace_agent_max_steps(user_message, max_steps)
    supervisor_strategy = resolve_subagent_execution_strategy(user_message)
    if effective_max_steps != max_steps:
        logger.info(
            "Workspace agent maxSteps adjusted: requested=%d effective=%d",
            max_steps,
            effective_max_steps,
        )
    runtime_request = AgentRuntimeRunRequest(
        workspaceId=workspace_id,
        workflowId=workflow_id,
        conversationId=conversation_id,
        messages=[
            AgentRuntimeMessage(role="system", content=system_prompt),
            *history_messages,
            AgentRuntimeMessage(role="user", content=user_message),
        ],
        tools=build_workspace_agent_tool_configs(),
        maxSteps=effective_max_steps,
        executionMode=supervisor_strategy.selected,
        approvalMode=approval_mode,
        approvedToolCallKeys=approved_tool_call_keys or set(),
        approvalDecision=approval_decision,
        approvalFeedback=approval_feedback,
    )
    try:
        if settings.agent_runtime_backend == "native":
            from app.services.workspace_agent.native_runtime_service import run_native_workspace_agent

            response = await run_native_workspace_agent(
                workspace_id=workspace_id,
                conversation_id=conversation_id,
                actor_user_id=trusted_actor_id,
                system_prompt=system_prompt,
                history_messages=history_messages,
                user_message=user_message,
                max_steps=effective_max_steps,
                model_config=model_config,
                session=session,
                progress_callback=progress_callback,
                abort_signal=abort_signal,
                approval_mode=approval_mode,
                approval_id=approval_id,
                approval_decision=approval_decision,
                approved_tool_call_keys=approved_tool_call_keys or set(),
                approval_feedback=approval_feedback,
                execution_strategy=supervisor_strategy.selected,
            )
        else:
            response = await AgentRuntime().run(
                runtime_request,
                model_config=model_config,
                session=session,
                tool_session_factory=session_factory.create_session,
                progress_callback=progress_callback,
                abort_signal=abort_signal,
                approval_state_id=approval_id,
                trusted_actor_id=trusted_actor_id,
            )
    except AbortError:
        response = _aborted_response(abort_signal, model_config)
    except AgentCapacityExceededError as exc:
        response = _runtime_rejected_response("agent_capacity_exceeded", model_config)
        response.structured.update(
            {
                "capacityWaitMs": max(0, int(exc.waited_seconds * 1000)),
                "retryAfterSeconds": exc.retry_after_seconds,
            }
        )
    except RunAlreadyActiveError:
        response = _runtime_rejected_response("run_already_active", model_config)
    except RunLeaseLostError:
        response = _runtime_rejected_response("run_lease_lost", model_config)
    route_meta = {
        "executionMode": "supervisor",
        "targetAgent": decision.target_agent,
        "reason": decision.reason,
        "confidence": decision.confidence,
        "fastPath": False,
        "planningStrategy": supervisor_strategy.to_dict(),
        "escalatedFrom": decision.target_agent if specialist_meta else None,
        "escalationReason": specialist_meta.get("escalationReason"),
    }
    response.structured = {**response.structured, "routeDecision": route_meta}
    specialist_call = specialist_meta.get("specialistToolCall")
    if isinstance(specialist_call, AgentRuntimeToolCall):
        response.tool_calls = [specialist_call, *response.tool_calls]
    specialist_citations = specialist_meta.get("specialistCitations") or []
    if specialist_citations:
        seen_urls = {citation.url for citation in response.citations if citation.url}
        response.citations = [
            *response.citations,
            *[citation for citation in specialist_citations if not citation.url or citation.url not in seen_urls],
        ]
    specialist_tokens = specialist_meta.get("specialistTokens") or {}
    for key in ("prompt", "completion", "total"):
        response.tokens[key] = int(response.tokens.get(key, 0)) + int(specialist_tokens.get(key, 0))
    return response
