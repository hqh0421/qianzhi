"""Workflow Copilot service.

This service coordinates workflow-scoped Copilot editing. It keeps the API
layer thin, persists the conversation trail, and delegates executable changes
to AgentRuntime workflow tools.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.copilot_payload import (
    build_workflow_copilot_system_prompt,
    build_workflow_copilot_user_message,
)
from app.core.agent.runtime import AgentRuntime
from app.core.agent.tools import create_default_agent_tool_registry
from app.libs.logging import get_logger, safe_log_preview
from app.models.conversation import ConversationMessage
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest
from app.schemas.copilot import WorkflowCopilotEditRequest, WorkflowCopilotEditResponse
from app.services import workflow_service


logger = get_logger("service.copilot")

COPILOT_HISTORY_TURNS = 10
COPILOT_HISTORY_MESSAGE_LIMIT = COPILOT_HISTORY_TURNS * 2


async def edit_workflow_with_copilot(
    session: AsyncSession,
    workflow_id: str,
    request: WorkflowCopilotEditRequest,
    *,
    model_config=None,
    progress_callback=None,
) -> WorkflowCopilotEditResponse:
    workflow = await workflow_service.get_workflow_db(session, workflow_id)
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")

    conversation_repo = ConversationRepository(session)
    conversation = (
        await conversation_repo.get(request.conversation_id)
        if request.conversation_id
        else await conversation_repo.get_or_create_default(workflow_id, title="工作流助手")
    )
    if not conversation or conversation.workflow_id != workflow_id:
        raise ValueError("会话不存在或不属于当前工作流")

    await conversation_repo.add_message(
        conversation,
        role="user",
        content=request.prompt,
        metadata={"source": "workflow_copilot_edit"},
    )
    history_rows = await conversation_repo.list_messages(
        conversation.id,
        limit=COPILOT_HISTORY_MESSAGE_LIMIT + 1,
    )
    history_messages = _build_history_messages(history_rows[:-1])

    registry = create_default_agent_tool_registry()
    system_prompt, prompt_meta = build_workflow_copilot_system_prompt(registry)
    user_message, context_meta = build_workflow_copilot_user_message(workflow, request.prompt)
    logger.info(
        "Workflow copilot dynamic prompt ready: tools=%d nodeTypes=%d promptLen=%d toolNames=%s",
        prompt_meta["toolCount"],
        prompt_meta["nodeTypeCount"],
        prompt_meta["promptLen"],
        prompt_meta["toolNames"],
    )
    logger.info(
        "Workflow copilot user context ready: workflow=%s nodes=%d edges=%d messageLen=%d snapshot=%s",
        context_meta["workflowId"],
        context_meta["nodeCount"],
        context_meta["edgeCount"],
        context_meta["messageLen"],
        safe_log_preview(context_meta.get("workflowSnapshot"), limit=1200),
    )
    logger.info(
        "Workflow copilot request start: workflow=%s conversation=%s apply=%s maxSteps=%d promptMeta=%s contextMeta=%s userPrompt=%s",
        workflow_id,
        conversation.id,
        request.apply,
        request.max_steps,
        safe_log_preview(prompt_meta, limit=1200),
        safe_log_preview(context_meta, limit=1200),
        safe_log_preview(request.prompt, limit=500),
    )

    runtime_response = await _run_copilot_runtime(
        workflow_id=workflow_id,
        system_prompt=system_prompt,
        history_messages=history_messages,
        user_message=user_message,
        max_steps=request.max_steps,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
    )
    workflow_diff = _merge_workflow_diffs(_collect_workflow_diffs(runtime_response.tool_calls))
    supervision = _supervise_copilot_edit(request.prompt, runtime_response.tool_calls, workflow_diff)

    retry_supervision = None
    if supervision["errors"] and supervision.get("shouldRetry"):
        retry_message = _build_supervised_retry_message(user_message, supervision["errors"])
        logger.warning(
            "Workflow copilot supervision retry: workflow=%s conversation=%s errors=%s",
            workflow_id,
            conversation.id,
            supervision["errors"],
        )
        runtime_response = await _run_copilot_runtime(
            workflow_id=workflow_id,
            system_prompt=system_prompt,
            history_messages=history_messages,
            user_message=retry_message,
            max_steps=max(request.max_steps, 6),
            model_config=model_config,
            session=session,
            progress_callback=progress_callback,
        )
        workflow_diff = _merge_workflow_diffs(_collect_workflow_diffs(runtime_response.tool_calls))
        retry_supervision = _supervise_copilot_edit(request.prompt, runtime_response.tool_calls, workflow_diff)
        supervision = retry_supervision

    runtime_errors = list(runtime_response.errors or [])
    runtime_errors.extend(supervision["errors"])
    updated_workflow = await workflow_service.get_workflow_db(session, workflow_id)

    # 如果工作流名称是通用名称，根据用户 prompt 更新为有意义的名称
    if updated_workflow and updated_workflow.get("name") in ("空白工作流", "智能工作流", "未命名工作流"):
        new_name = workflow_service._infer_workflow_name(request.prompt)
        updated_workflow["name"] = new_name
        await workflow_service.save_workflow_db(session, updated_workflow)

    logger.info(
        "Workflow copilot request finished: workflow=%s conversation=%s status=%s toolCalls=%d errors=%d workflowDiff=%s response=%s",
        workflow_id,
        conversation.id,
        "failed" if runtime_errors else runtime_response.status,
        len(runtime_response.tool_calls or []),
        len(runtime_errors),
        safe_log_preview(workflow_diff, limit=1200),
        safe_log_preview(runtime_response.model_dump(by_alias=True), limit=1800),
    )

    status = "failed" if runtime_errors else runtime_response.status
    content = _build_assistant_content(runtime_response.content, runtime_response.tool_calls, runtime_errors)
    await conversation_repo.add_message(
        conversation,
        role="assistant",
        content=content,
        tool_calls=[call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
        workflow_diff=workflow_diff,
        metadata={
            "source": "workflow_copilot_edit",
            "status": status,
            "tokens": runtime_response.tokens,
            "toolCallCount": len(runtime_response.tool_calls or []),
            "supervision": supervision,
            "retrySupervision": retry_supervision,
            "promptMeta": prompt_meta,
            "contextMeta": context_meta,
        },
    )

    return WorkflowCopilotEditResponse(
        workflowId=workflow_id,
        conversationId=conversation.id,
        content=content,
        status=status,
        toolCalls=runtime_response.tool_calls,
        workflowDiff=workflow_diff,
        workflow=updated_workflow,
        errors=runtime_errors,
    )


async def _run_copilot_runtime(
    *,
    workflow_id: str,
    system_prompt: str,
    history_messages: list[AgentRuntimeMessage],
    user_message: str,
    max_steps: int,
    model_config=None,
    session: AsyncSession | None = None,
    progress_callback=None,
):
    runtime_request = AgentRuntimeRunRequest(
        workflowId=workflow_id,
        messages=[
            AgentRuntimeMessage(role="system", content=system_prompt),
            *history_messages,
            AgentRuntimeMessage(role="user", content=user_message),
        ],
        tools=[],
        maxSteps=max_steps,
    )
    return await AgentRuntime().run(
        runtime_request,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
    )


def _build_supervised_retry_message(user_message: str, errors: list[str]) -> str:
    return (
        f"{user_message}\n\n"
        "上一轮没有通过工作流编辑验收，原因：\n"
        + "\n".join(f"- {error}" for error in errors)
        + "\n\n请重新执行。必须调用 `workflow` 子智能体，让它使用 `edit_workflow` 完成实际修改；"
        "不要只输出自然语言总结。完成后必须能产生非空 workflow diff。"
    )


def _collect_workflow_diffs(tool_calls: list[Any]) -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    for call in tool_calls or []:
        result = getattr(call, "result", None) or {}
        if not isinstance(result, dict):
            continue
        diff = result.get("workflowDiff")
        if isinstance(diff, dict) and diff:
            diffs.append(diff)
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                diffs.extend(_collect_workflow_diffs_from_dicts(nested))
    return diffs


def _collect_workflow_diffs_from_dicts(tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    for call in tool_calls or []:
        if not isinstance(call, dict):
            continue
        result = call.get("result") or {}
        if not isinstance(result, dict):
            continue
        diff = result.get("workflowDiff")
        if isinstance(diff, dict) and diff:
            diffs.append(diff)
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                diffs.extend(_collect_workflow_diffs_from_dicts(nested))
    return diffs


def _supervise_copilot_edit(
    prompt: str,
    tool_calls: list[Any],
    workflow_diff: dict[str, Any],
) -> dict[str, Any]:
    """Deterministic supervisor for workflow edit requests.

    This mirrors Sim's server-side stance: tool execution and workflow diffs are
    authoritative; natural-language claims are not evidence of completed work.
    """
    tool_names = _collect_tool_names(tool_calls)
    changed = _workflow_diff_has_changes(workflow_diff)
    expects_change = _is_mutation_request(prompt)
    expects_llm_prompt_change = _is_llm_prompt_request(prompt)
    errors: list[str] = []

    if expects_change and not tool_names:
        errors.append("Copilot 未调用任何工具，不能确认已实际修改工作流。")
    if expects_change and "workflow" not in tool_names and "edit_workflow" not in tool_names:
        errors.append("Copilot 未委派 workflow 子智能体或 edit_workflow 工具，未进入工作流编辑链路。")
    if expects_change and "edit_workflow" not in tool_names:
        errors.append("Copilot 未调用 edit_workflow，未执行可验证的工作流编辑操作。")
    if expects_change and not changed:
        errors.append("Copilot 未产生任何工作流 diff，未检测到实际变更。")
    if expects_llm_prompt_change and changed and not _diff_updates_llm_system_prompt(workflow_diff):
        errors.append("用户要求修改大模型提示词，但 diff 中未检测到 LLM 节点 config.systemPrompt 变更。")

    return {
        "expectsChange": expects_change,
        "expectsLlmPromptChange": expects_llm_prompt_change,
        "toolNames": tool_names,
        "hasWorkflowDiff": changed,
        "llmSystemPromptUpdated": _diff_updates_llm_system_prompt(workflow_diff),
        "shouldRetry": bool(errors) and expects_change and _is_retryable_supervision_failure(tool_names, changed),
        "errors": errors,
    }


def _collect_tool_names(tool_calls: list[Any]) -> list[str]:
    names: list[str] = []
    for call in tool_calls or []:
        name = getattr(call, "name", "")
        if name:
            names.append(str(name))
        result = getattr(call, "result", None) or {}
        if not isinstance(result, dict):
            continue
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                names.extend(_collect_tool_names_from_dicts(nested))
    return names


def _is_retryable_supervision_failure(tool_names: list[str], changed: bool) -> bool:
    # If edit_workflow ran and produced a diff, a domain-specific mismatch
    # should be surfaced instead of blindly retrying.
    return not tool_names or "edit_workflow" not in tool_names or not changed


def _collect_tool_names_from_dicts(tool_calls: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for call in tool_calls or []:
        if not isinstance(call, dict):
            continue
        name = call.get("name")
        if name:
            names.append(str(name))
        result = call.get("result") or {}
        if not isinstance(result, dict):
            continue
        data = result.get("data")
        if isinstance(data, dict):
            nested = data.get("toolCalls")
            if isinstance(nested, list):
                names.extend(_collect_tool_names_from_dicts(nested))
    return names


def _is_mutation_request(prompt: str) -> bool:
    text = (prompt or "").lower()
    keywords = (
        "修改", "改", "更新", "调整", "优化", "增加", "新增", "添加", "删除", "移除",
        "替换", "接入", "配置", "提示词", "系统提示词", "prompt", "systemprompt",
        "rename", "update", "change", "edit", "delete", "add", "remove",
    )
    return any(keyword in text for keyword in keywords)


def _is_llm_prompt_request(prompt: str) -> bool:
    text = (prompt or "").lower()
    has_llm_target = any(keyword in text for keyword in ("大模型", "llm", "模型节点", "ai节点", "ai 节点"))
    has_prompt_intent = any(keyword in text for keyword in ("提示词", "系统提示词", "prompt", "systemprompt", "指令"))
    return has_llm_target and has_prompt_intent


def _workflow_diff_has_changes(diff: dict[str, Any]) -> bool:
    return any(
        bool(diff.get(key))
        for key in ("addedNodes", "updatedNodes", "removedNodeIds", "addedEdges", "updatedEdges", "removedEdgeIds")
    )


def _diff_updates_llm_system_prompt(diff: dict[str, Any]) -> bool:
    for node in diff.get("addedNodes") or []:
        if not isinstance(node, dict):
            continue
        if node.get("type") == "llm" and (node.get("config") or {}).get("systemPrompt"):
            return True

    for item in diff.get("updatedNodes") or []:
        if not isinstance(item, dict):
            continue
        before = item.get("before") or {}
        after = item.get("after") or {}
        if not isinstance(before, dict) or not isinstance(after, dict):
            continue
        if after.get("type") != "llm" and before.get("type") != "llm":
            continue
        before_prompt = (before.get("config") or {}).get("systemPrompt")
        after_prompt = (after.get("config") or {}).get("systemPrompt")
        if after_prompt and after_prompt != before_prompt:
            return True
    return False


def _merge_workflow_diffs(diffs: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, Any] = {
        "addedNodes": [],
        "updatedNodes": [],
        "removedNodeIds": [],
        "addedEdges": [],
        "updatedEdges": [],
        "removedEdgeIds": [],
    }
    workflow_id = None
    for diff in diffs:
        if not diff:
            continue
        workflow_id = workflow_id or diff.get("workflowId")
        for key in merged:
            value = diff.get(key) or []
            if isinstance(value, list):
                merged[key].extend(value)
    if workflow_id:
        merged["workflowId"] = workflow_id
    return merged


def _build_assistant_content(content: str, tool_calls: list[Any], errors: list[str]) -> str:
    if errors:
        return f"修改失败：{errors[0]}"
    changed = [call for call in tool_calls if (call.result or {}).get("workflowDiff")]
    if changed:
        summaries = [str((call.result or {}).get("summary") or call.name) for call in changed]
        return "已完成：" + "；".join(summaries)
    return content or "我已查看当前工作流，暂未做结构修改。"


def _build_history_messages(rows: list[ConversationMessage]) -> list[AgentRuntimeMessage]:
    messages: list[AgentRuntimeMessage] = []
    for row in rows:
        if row.role not in {"user", "assistant", "system"}:
            continue
        content = (row.content or "").strip()
        if not content:
            continue
        messages.append(AgentRuntimeMessage(role=row.role, content=content))
    return messages
