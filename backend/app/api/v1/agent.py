"""Agent APIs."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.config import settings
from app.core.agent.abort import AbortSignal
from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.core.agent.dynamic_tools.service import DynamicToolService
from app.core.agent.runtime import AgentRuntime
from app.core.agent.tool_catalog import build_exposed_tool_catalog
from app.db.session_factory import close_session_safely, rollback_session_safely, session_factory
from app.libs.logging import get_logger
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.schemas.agent_runtime import AgentRuntimeRunRequest, AgentRuntimeRunResponse
from app.schemas.agent_tool import (
    AgentToolExecuteRequest,
    AgentToolExecuteResponse,
    AgentToolListResponse,
    AgentToolSchema,
    DynamicToolDeleteResponse,
    DynamicToolUpsertRequest,
)
from app.services import agent_chat_service
from app.services.agent_event_store import replay_agent_events
from app.services.model_service import ModelConfigService

logger = get_logger("api.agent")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


class BatchToolCallItem(BaseModel):
    tool: str
    payload: dict = Field(default_factory=dict)


class BatchToolCallRequest(BaseModel):
    calls: list[BatchToolCallItem]
    stop_on_failure: bool = Field(default=True, alias="stopOnFailure")


class BatchToolCallResponse(BaseModel):
    results: list[AgentToolExecuteResponse]
    all_ok: bool = Field(alias="allOk")
    total: int
    succeeded: int
    failed: int


class AgentChatWrapper(BaseModel):
    result: AgentChatResponse


@router.get("/events")
async def list_agent_run_events(
    conversation_id: str = Query(alias="conversationId", min_length=1, max_length=80),
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
):
    """Replay persisted events for one conversation in the authenticated workspace."""
    session = session_factory.create_session()
    try:
        result = await replay_agent_events(
            session,
            workspace_id=current_workspace_id(),
            conversation_id=conversation_id,
            after_id=after,
            limit=limit,
        )
        if result is None:
            raise HTTPException(status_code=404, detail="会话不存在")
        rows, next_cursor, has_more = result
        return {
            "events": [
                {
                    "id": row.id,
                    "runId": row.run_id,
                    "sequence": row.sequence,
                    "type": row.event_type,
                    "phase": row.phase,
                    "status": row.status,
                    "name": row.name,
                    "detail": row.detail,
                    "createdAt": row.created_at,
                }
                for row in rows
            ],
            "nextCursor": next_cursor,
            "hasMore": has_more,
        }
    finally:
        await session.close()


@router.get("/tools", response_model=AgentToolListResponse)
async def list_agent_tools(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    workspace_id = current_workspace_id()
    session = session_factory.create_session()
    try:
        registry = await load_agent_tool_registry(
            session=session,
            workspace_id=workspace_id,
            actor_user_id=context.user.id if context.user else None,
        )
        return AgentToolListResponse(
            tools=[AgentToolSchema.model_validate(tool) for tool in build_exposed_tool_catalog(registry)]
        )
    finally:
        await session.close()


@router.get("/tools/categories")
async def list_tool_categories(workspace_id: str | None = Query(default=None, alias="workspaceId")):
    workspace_id = current_workspace_id()
    session = session_factory.create_session()
    try:
        registry = await load_agent_tool_registry(session=session, workspace_id=workspace_id)
        categories: dict[str, list[dict]] = {}
        for tool in build_exposed_tool_catalog(registry):
            cat = str(tool.get("category") or "other")
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(tool)
        return {"categories": categories, "totalCount": sum(len(items) for items in categories.values())}
    finally:
        await session.close()


@router.post("/tools/{tool_name}/invoke", response_model=AgentToolExecuteResponse)
async def invoke_agent_tool(
    tool_name: str,
    body: AgentToolExecuteRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /agents/tools/%s/invoke", tool_name)
    session = session_factory.create_session()
    try:
        workspace_id = current_workspace_id()
        payload = {**body.payload, "workspaceId": workspace_id, "workspace_id": workspace_id}
        registry = await load_agent_tool_registry(
            session=session,
            workspace_id=workspace_id,
            actor_user_id=context.user.id if context.user else None,
        )
        result = await registry.execute(
            tool_name,
            payload,
            session=session,
            runtime_context={"actor_user_id": context.user.id} if context.user else None,
        )
        if result.ok and payload.get("dryRun") is not True:
            await session.commit()
        else:
            await session.rollback()
        return AgentToolExecuteResponse(tool=tool_name, **result.to_dict())
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Invoke agent tool failed: %s", tool_name)
        raise
    finally:
        await session.close()


@router.post("/tools/batch", response_model=BatchToolCallResponse)
async def batch_invoke_tools(
    body: BatchToolCallRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    logger.info("POST /agents/tools/batch: %d calls", len(body.calls))
    session = session_factory.create_session()
    results: list[AgentToolExecuteResponse] = []
    succeeded = 0
    failed = 0
    should_stop = False
    registry_cache: dict[str | None, object] = {}
    try:
        for i, call in enumerate(body.calls):
            if should_stop:
                results.append(
                    AgentToolExecuteResponse(
                        tool=call.tool,
                        ok=False,
                        summary="已跳过（前序调用失败）",
                        errors=["前序调用失败，已停止执行"],
                    )
                )
                continue
            try:
                workspace_id = current_workspace_id()
                payload = {**call.payload, "workspaceId": workspace_id, "workspace_id": workspace_id}
                registry = registry_cache.get(workspace_id)
                if registry is None:
                    registry = await load_agent_tool_registry(
                        session=session,
                        workspace_id=workspace_id,
                        actor_user_id=context.user.id if context.user else None,
                    )
                    registry_cache[workspace_id] = registry
                result = await registry.execute(
                    call.tool,
                    payload,
                    session=session,
                    runtime_context={"actor_user_id": context.user.id} if context.user else None,
                )
                if result.ok:
                    succeeded += 1
                else:
                    failed += 1
                    if body.stop_on_failure:
                        should_stop = True
                results.append(AgentToolExecuteResponse(tool=call.tool, **result.to_dict()))
            except ValueError as exc:
                failed += 1
                results.append(
                    AgentToolExecuteResponse(
                        tool=call.tool,
                        ok=False,
                        summary=f"参数错误: {str(exc)[:100]}",
                        errors=[str(exc)],
                    )
                )
                if body.stop_on_failure:
                    should_stop = True
            except Exception as exc:
                failed += 1
                logger.exception("Batch tool call failed: %s", call.tool)
                results.append(
                    AgentToolExecuteResponse(
                        tool=call.tool,
                        ok=False,
                        summary=f"执行异常: {str(exc)[:100]}",
                        errors=[str(exc)],
                    )
                )
                if body.stop_on_failure:
                    should_stop = True
        all_success = all(r.ok for r in results)
        if all_success and not should_stop:
            await session.commit()
        else:
            await session.rollback()
        return BatchToolCallResponse(
            results=results,
            allOk=all_success,
            total=len(body.calls),
            succeeded=succeeded,
            failed=failed,
        )
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/tools/dynamic", response_model=AgentToolSchema)
async def upsert_dynamic_tool(
    body: DynamicToolUpsertRequest,
    _: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    # 安全门禁: toolType=mcp 且 config.command 会在服务器上 spawn 子进程。
    if body.tool_type == "mcp" and body.config.get("command") and not settings.mcp_stdio_enabled:
        raise HTTPException(status_code=403, detail="服务端 MCP stdio 默认关闭，请由部署者显式启用")
    session = session_factory.create_session()
    try:
        payload = body.model_dump()
        payload["workspace_id"] = current_workspace_id()
        record = await DynamicToolService(session).save_tool(payload)
        await session.commit()
        registry = await load_agent_tool_registry(session=session, workspace_id=record.workspace_id)
        catalog = build_exposed_tool_catalog(registry)
        tool = next((item for item in catalog if item.get("name") == record.name), None)
        if not tool:
            raise HTTPException(status_code=500, detail="动态工具已保存，但注册表加载失败")
        return AgentToolSchema.model_validate(tool)
    except HTTPException:
        await session.rollback()
        raise
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        logger.exception("Upsert dynamic tool failed")
        raise
    finally:
        await session.close()


@router.delete("/tools/dynamic/{tool_name}", response_model=DynamicToolDeleteResponse)
async def delete_dynamic_tool(
    tool_name: str,
    _: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        ok = await DynamicToolService(session).delete_tool(tool_name, current_workspace_id())
        await session.commit()
        return DynamicToolDeleteResponse(ok=ok, name=tool_name)
    except Exception:
        await session.rollback()
        logger.exception("Delete dynamic tool failed: %s", tool_name)
        raise
    finally:
        await session.close()


@router.post("/runtime/run", response_model=AgentRuntimeRunResponse)
async def run_agent_runtime(
    body: AgentRuntimeRunRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    body = body.model_copy(update={"workspace_id": current_workspace_id()})
    logger.info("POST /agents/runtime/run messages=%d tools=%d", len(body.messages), len(body.tools))
    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(current_workspace_id())
        runtime = AgentRuntime()
        result = await runtime.run(
            body,
            model_config=config,
            session=session,
            trusted_actor_id=context.user.id if context.user else None,
        )
        if result.status in {"succeeded", "waiting_approval"}:
            await session.commit()
        else:
            await session.rollback()
        return result
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Agent runtime failed")
        raise
    finally:
        await session.close()


class AgentResumeRequest(BaseModel):
    conversation_id: str = Field(alias="conversationId")
    prompt: str | None = None


@router.post("/runtime/resume", response_model=AgentRuntimeRunResponse)
async def resume_agent_runtime(
    body: AgentResumeRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """Resume an agent runtime from the last saved state for a conversation."""
    logger.info("POST /agents/runtime/resume conversation=%s", body.conversation_id)
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(current_workspace_id())

        # Load the last saved state
        from app.services.agent_runtime_state_service import get_latest_runtime_state

        saved_state = await get_latest_runtime_state(
            session,
            body.conversation_id,
            workspace_id=current_workspace_id(),
        )

        if not saved_state:
            raise HTTPException(status_code=404, detail=f"No saved state found for conversation {body.conversation_id}")

        if saved_state.status not in ("running", "aborted", "failed"):
            raise HTTPException(status_code=400, detail=f"Cannot resume state with status: {saved_state.status}")

        logger.info(
            "Resuming from state: id=%s step=%d messages=%d status=%s",
            saved_state.id,
            saved_state.current_step,
            len(saved_state.messages),
            saved_state.status,
        )

        # Build a minimal request to continue from saved state
        from app.schemas.agent_runtime import AgentRuntimeRunRequest

        request = AgentRuntimeRunRequest(
            conversationId=body.conversation_id,
            workflowId=saved_state.workflow_id,
            workspaceId=current_workspace_id(),
            messages=[],  # Will be loaded from saved state
            max_steps=20,  # Allow more steps for resume
        )

        runtime = AgentRuntime()
        result = await runtime.run(
            request,
            model_config=config,
            session=session,
            resume_state_id=body.conversation_id,
        )

        if result.status in {"succeeded", "waiting_approval"}:
            await session.commit()
        else:
            await session.rollback()
        return result
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Agent runtime resume failed")
        raise
    finally:
        await session.close()


def _reject_unsupported_chat_replay(key: str | None) -> None:
    """Reject even the streaming request before creating a session or sending SSE."""
    try:
        agent_chat_service.validate_chat_idempotency_key(key)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "code": agent_chat_service.CHAT_IDEMPOTENCY_UNSUPPORTED,
                "retryable": False,
                "message": (
                    "Chat request replay keys are currently unsupported. "
                    "Do not automatically retry without the header. "
                    "Reconcile any prior attempt before sending a new request."
                ),
            },
        ) from exc


@router.post("/chat", response_model=AgentChatWrapper)
async def run_agent_chat(
    body: AgentChatRequest,
    x_idempotency_key: Annotated[str | None, Header(alias="X-Idempotency-Key")] = None,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    _reject_unsupported_chat_replay(x_idempotency_key)
    body = body.model_copy(update={"workspace_id": current_workspace_id()})
    logger.info(
        "POST /agents/chat surface=%s workflow=%s workspace=%s conversation=%s "
        "attachments=%d resources=%d",
        body.surface,
        body.workflow_id or "-",
        body.workspace_id or "-",
        body.conversation_id or "-",
        len(body.attachments),
        len(body.resource_refs),
    )
    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(current_workspace_id())
        result = await agent_chat_service.execute_agent_chat(
            session,
            body,
            model_config=config,
            idempotency_key=x_idempotency_key,
            trusted_actor_id=context.user.id if context.user else None,
        )
        if result.status in {"succeeded", "waiting_approval"}:
            await session.commit()
        else:
            await session.rollback()
        return AgentChatWrapper(result=result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Agent chat failed")
        raise
    finally:
        await session.close()


@router.post("/chat/stream")
async def run_agent_chat_stream(
    body: AgentChatRequest,
    x_idempotency_key: Annotated[str | None, Header(alias="X-Idempotency-Key")] = None,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """Stream a generic agent chat response over SSE and persist the same turn."""
    _reject_unsupported_chat_replay(x_idempotency_key)
    workspace_id = current_workspace_id()
    body = body.model_copy(update={"workspace_id": workspace_id})

    async def event_stream():
        logger.info(
            "POST /agents/chat/stream surface=%s workflow=%s workspace=%s conversation=%s "
            "attachments=%d resources=%d",
            body.surface,
            body.workflow_id or "-",
            body.workspace_id or "-",
            body.conversation_id or "-",
            len(body.attachments),
            len(body.resource_refs),
        )
        session = session_factory.create_session()
        abort_signal = AbortSignal()
        started_at = time.time()
        progress_queue: asyncio.Queue[dict] = asyncio.Queue()
        agent_task: asyncio.Task | None = None
        planning_started = False
        executing_started = False
        executing_failed = False
        # 尚未被降级进思考区的流式字符数（收尾轮正文）。工具轮收口时清零。
        _streamed_uncollected_chars = 0
        emitted_approval_keys: set[str] = set()
        heartbeat_index = 0
        try:
            yield _activity("收到请求", body.prompt[:120], kind="start", step_id="analyzing")

            service = ModelConfigService(session)
            config = await service.get_config(workspace_id)

            async def _push_progress(event: dict) -> None:
                await progress_queue.put(event)

            async def _run_agent_chat():
                return await agent_chat_service.execute_agent_chat(
                    session,
                    body,
                    model_config=config,
                    progress_callback=_push_progress,
                    abort_signal=abort_signal,
                    idempotency_key=x_idempotency_key,
                    trusted_actor_id=context.user.id if context.user else None,
                )

            agent_task = asyncio.create_task(_run_agent_chat())
            # Drain progress that was queued immediately before the runtime
            # task completed; otherwise the final tool/subagent events can be
            # lost when task.done() flips between loop iterations.
            while not agent_task.done() or not progress_queue.empty():
                try:
                    event = await asyncio.wait_for(progress_queue.get(), timeout=5)
                except asyncio.TimeoutError:
                    if agent_task.done():
                        break
                    heartbeat_index += 1
                    step_id = "executing" if executing_started else "analyzing"
                    message = "正在执行工具或等待子智能体结果" if executing_started else "正在分析问题并规划下一步"
                    yield _sse_data(
                        {
                            "type": "heartbeat",
                            "data": {
                                "stepId": step_id,
                                "elapsedMs": int((time.time() - started_at) * 1000),
                                "message": message,
                                "heartbeatIndex": heartbeat_index,
                            },
                        }
                    )
                    yield _activity("持续处理中", message, kind="heartbeat", step_id=step_id)
                    continue

                event = _normalize_native_progress_event(event)
                if event is None:
                    continue
                event_type = event.get("type")
                if event_type == "route_decided":
                    execution_mode = str(event.get("executionMode") or "supervisor")
                    target_agent = str(event.get("targetAgent") or "")
                    route_detail = (
                        f"高置信只读任务，直接交给 {target_agent} 子智能体"
                        if execution_mode == "specialist" and target_agent
                        else "由超级智能体继续规划和审核"
                    )
                    yield _sse_data(
                        {
                            "type": "route:decided",
                            "data": {
                                "executionMode": execution_mode,
                                "targetAgent": target_agent or None,
                                "reason": event.get("reason"),
                                "confidence": event.get("confidence"),
                            },
                        }
                    )
                    yield _activity("完成任务路由", route_detail, kind="analysis", step_id="analyzing")
                elif event_type == "route_escalated":
                    source_agent = str(event.get("from") or "专业")
                    yield _sse_data(
                        {
                            "type": "route:escalated",
                            "data": {
                                "from": event.get("from"),
                                "to": event.get("to"),
                                "reason": event.get("reason"),
                            },
                        }
                    )
                    yield _activity(
                        "升级到超级智能体",
                        f"{source_agent} 子智能体结果需要进一步审核",
                        kind="analysis",
                        step_id="analyzing",
                    )
                elif event_type == "model_step_started":
                    planning_started = True
                    yield _sse_data(
                        {
                            "type": "step:started",
                            "data": {
                                "stepId": "analyzing",
                                "label": "分析问题",
                                "description": "理解当前请求并规划动作",
                            },
                        }
                    )
                    yield _sse_data(
                        {
                            "type": "step:updated",
                            "data": {
                                "stepId": "analyzing",
                                "detail": f"第 {event.get('step', 1)} 轮分析中",
                                "status": "running",
                            },
                        }
                    )
                    yield _activity(
                        f"第 {event.get('step', 1)} 轮分析",
                        "模型正在理解问题并规划执行路径",
                        step_id="analyzing",
                    )
                elif event_type == "model_step_completed":
                    tool_calls = event.get("toolCalls") or event.get("tool_calls") or []
                    detail = "模型已完成本轮分析"
                    if tool_calls:
                        detail = f"模型已规划下一步动作：{', '.join(str(name) for name in tool_calls)}"
                    yield _sse_data(
                        {
                            "type": "step:updated",
                            "data": {
                                "stepId": "analyzing",
                                "detail": detail,
                                "status": "running",
                            },
                        }
                    )
                    content_preview = str(event.get("contentPreview") or "").strip()
                    if content_preview:
                        yield _activity("模型输出", content_preview, kind="analysis", step_id="analyzing")
                    # 工具轮收口：该轮已流入正文的叙述性文本不是最终答案，降级进
                    # 思考区（chunk:demote 让前端把正文末尾 N 字符迁移到生成活动）。
                    # 收尾轮（无 tool_calls）不打扰正文，保持 token 级流式体验。
                    if tool_calls:
                        if _streamed_uncollected_chars > 0:
                            yield _sse_data(
                                {
                                    "type": "chunk:demote",
                                    "data": {"chars": _streamed_uncollected_chars},
                                }
                            )
                        _streamed_uncollected_chars = 0
                elif event_type == "tool_started":
                    tool_name = str(event.get("tool") or "")
                    if planning_started:
                        yield _sse_data(
                            {
                                "type": "step:completed",
                                "data": {"stepId": "analyzing", "status": "completed"},
                            }
                        )
                    if not executing_started:
                        executing_started = True
                        yield _sse_data(
                            {
                                "type": "step:started",
                                "data": {
                                    "stepId": "executing",
                                    "label": "执行操作",
                                    "description": "按需调用工具或子智能体",
                                },
                            }
                        )
                    yield _sse_data(
                        {
                            "type": "step:updated",
                            "data": {
                                "stepId": "executing",
                                "detail": f"正在调用 {tool_name}",
                                "status": "running",
                            },
                        }
                    )
                    yield _activity(f"调用 {tool_name}", "正在执行工具", kind="tool", step_id="executing")
                    # 模块 20 FR-2：工具帧供前端折叠台账实时消费（activity 仍发，面板收起态不冲突）
                    yield _sse_data({"type": "tool:started", "data": {"tool": tool_name}})
                elif event_type == "tool_completed":
                    tool_name = str(event.get("tool") or "")
                    ok = bool(event.get("ok"))
                    summary = str(event.get("summary") or "")
                    trace = event.get("trace") if isinstance(event.get("trace"), dict) else {}
                    if not ok:
                        executing_failed = True
                    if not executing_started:
                        executing_started = True
                        yield _sse_data(
                            {
                                "type": "step:started",
                                "data": {
                                    "stepId": "executing",
                                    "label": "执行操作",
                                    "description": "按需调用工具或子智能体",
                                },
                            }
                        )
                    yield _sse_data(
                        {
                            "type": "step:updated",
                            "data": {
                                "stepId": "executing",
                                "detail": summary or f"{tool_name} 已返回结果",
                                "status": "running" if ok else "error",
                                "trace": trace,
                            },
                        }
                    )
                    quality = trace.get("quality") if isinstance(trace, dict) else None
                    budget = trace.get("budget") if isinstance(trace, dict) else None
                    activity_detail = summary or f"{tool_name} 已{'成功' if ok else '失败'}"
                    if isinstance(quality, dict):
                        quality_label = quality.get("level")
                        if quality.get("score") is not None:
                            quality_label = f"{quality.get('score')}({quality_label})"
                        activity_detail += f"；质量 {quality_label}"
                    if isinstance(budget, dict):
                        activity_detail += f"；剩余预算 {budget.get('remainingCalls')}/{budget.get('maxCalls')}"
                    yield _activity(
                        f"{tool_name} {'完成' if ok else '失败'}",
                        activity_detail,
                        kind="success" if ok else "error",
                        step_id="executing",
                    )
                    yield _sse_data(
                        {
                            "type": "tool:completed",
                            "data": {"tool": tool_name, "ok": ok, "durationMs": event.get("durationMs")},
                        }
                    )
                elif event_type in {"tool_approval_required", "subagent_tool_approval_required"}:
                    tool_name = str(event.get("tool") or "")
                    agent_name = str(event.get("subagentName") or event.get("name") or "")
                    detail = f"{agent_name + ' 子智能体将' if agent_name else ''}调用 {tool_name}，等待你的确认"
                    yield _sse_data(
                        {
                            "type": "approval:required",
                            "data": {
                                "tool": tool_name,
                                "arguments": event.get("arguments") or {},
                                "approvalKey": event.get("approvalKey"),
                                "approvalId": event.get("approvalId"),
                                "approvalKeys": event.get("approvalKeys") or [event.get("approvalKey")],
                                "subagentName": agent_name or None,
                            },
                        }
                    )
                    emitted_approval_keys.add(_approval_event_key(event))
                    yield _activity("等待审批", detail, kind="info", step_id="executing")
                elif event_type == "approval_rejected":
                    yield _sse_data(
                        {
                            "type": "approval:rejected",
                            "data": {
                                "approvalId": event.get("approvalId"),
                                "feedback": event.get("feedback"),
                            },
                        }
                    )
                elif event_type == "subagent_started":
                    if planning_started:
                        yield _sse_data(
                            {
                                "type": "step:completed",
                                "data": {"stepId": "analyzing", "status": "completed"},
                            }
                        )
                    if not executing_started:
                        executing_started = True
                        yield _sse_data(
                            {
                                "type": "step:started",
                                "data": {
                                    "stepId": "executing",
                                    "label": "执行操作",
                                    "description": "按需调用工具或子智能体",
                                },
                            }
                        )
                    yield _sse_data(
                        {
                            "type": "subagent:started",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "task": event.get("task"),
                            },
                        }
                    )
                    yield _activity(
                        f"启动 {event.get('name')} 子智能体",
                        str(event.get("task") or ""),
                        kind="subagent",
                        step_id="executing",
                    )
                elif event_type == "subagent_model_step":
                    yield _sse_data(
                        {
                            "type": "subagent:model_step",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "step": event.get("step"),
                                "maxSteps": event.get("maxSteps"),
                                "toolCalls": event.get("toolCalls") or [],
                                "durationMs": event.get("durationMs", 0),
                            },
                        }
                    )
                    detail = f"第 {event.get('step', 0)}/{event.get('maxSteps', 0)} 步"
                    tool_calls = event.get("toolCalls") or []
                    if tool_calls:
                        detail += f"，调用: {', '.join(str(name) for name in tool_calls)}"
                    yield _activity(f"{event.get('name')} 分析中", detail, kind="subagent", step_id="executing")
                elif event_type == "subagent_strategy_selected":
                    selected = str(event.get("selected") or "react")
                    yield _sse_data(
                        {
                            "type": "subagent:strategy_selected",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "requested": event.get("requested"),
                                "selected": selected,
                                "score": event.get("score", 0),
                                "signals": event.get("signals") or [],
                                "reason": event.get("reason"),
                            },
                        }
                    )
                    yield _activity(
                        f"{event.get('name')} 选择执行策略",
                        "Plan-and-Execute" if selected == "plan_and_execute" else "ReAct（低延迟）",
                        kind="analysis",
                        step_id="executing",
                    )
                elif event_type in {"subagent_plan_created", "subagent_replanned"}:
                    replanned = event_type == "subagent_replanned"
                    yield _sse_data(
                        {
                            "type": "subagent:replanned" if replanned else "subagent:plan_created",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "stepCount": event.get("stepCount", 0),
                                "replanCount": event.get("replanCount", 0),
                                "source": event.get("source"),
                            },
                        }
                    )
                    yield _activity(
                        f"{event.get('name')} {'修订' if replanned else '生成'}执行计划",
                        f"共 {event.get('stepCount', 0)} 步",
                        kind="analysis",
                        step_id="executing",
                    )
                elif event_type == "subagent_tool_started":
                    yield _sse_data(
                        {
                            "type": "subagent:tool_started",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "tool": event.get("tool"),
                            },
                        }
                    )
                    yield _activity(
                        f"{event.get('name')} 调用 {event.get('tool')}",
                        "正在执行...",
                        kind="tool",
                        step_id="executing",
                    )
                elif event_type == "subagent_tool_completed":
                    ok = bool(event.get("ok"))
                    if not ok:
                        executing_failed = True
                    yield _sse_data(
                        {
                            "type": "subagent:tool_completed",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "tool": event.get("tool"),
                                "ok": ok,
                                "summary": event.get("summary"),
                                "durationMs": event.get("durationMs", 0),
                            },
                        }
                    )
                    yield _activity(
                        f"{event.get('tool')} {'完成' if ok else '失败'}",
                        str(event.get("summary") or ""),
                        kind="success" if ok else "error",
                        step_id="executing",
                    )
                elif event_type == "subagent_completed":
                    ok = bool(event.get("ok"))
                    if not ok:
                        executing_failed = True
                    yield _sse_data(
                        {
                            "type": "subagent:completed",
                            "data": {
                                "spanId": event.get("spanId"),
                                "name": event.get("name"),
                                "ok": ok,
                                "toolCallCount": event.get("toolCallCount", 0),
                                "durationMs": event.get("durationMs", 0),
                                "executionStrategy": event.get("executionStrategy"),
                                "strategyScore": event.get("strategyScore", 0),
                                "planStepCount": event.get("planStepCount", 0),
                                "replanCount": event.get("replanCount", 0),
                            },
                        }
                    )
                    yield _activity(
                        f"{event.get('name')} 子智能体{'完成' if ok else '失败'}",
                        f"执行了 {event.get('toolCallCount', 0)} 个工具，耗时 {event.get('durationMs', 0)}ms",
                        kind="success" if ok else "error",
                        step_id="executing",
                    )
                elif event_type == "model_reasoning_delta":
                    # 模型思考原文：前端在思考面板内流式展示
                    reasoning_text = str(event.get("text") or "")
                    if reasoning_text:
                        yield _sse_data({"type": "reasoning", "data": {"text": reasoning_text}})
                elif event_type == "model_text_chunk":
                    # 流式文本片段：实时推送给前端；是否属于最终回答由该轮
                    # model_step_completed（tool_calls 定性）决定的降级帧裁决。
                    delta_text = str(event.get("text") or "")
                    if delta_text:
                        _streamed_uncollected_chars += len(delta_text)
                        yield _sse_data({"type": "chunk", "data": {"text": delta_text}})

            result = await agent_task
            if result.status in {"succeeded", "waiting_approval"}:
                await session.commit()
            elif result.status == "aborted":
                await session.rollback()
                yield _sse_data({"type": "aborted", "data": {"reason": abort_signal.reason or "cancelled"}})
                return
            else:
                await session.rollback()

            # Native approval events are deliberately minimal persisted facts.
            # Publish the authoritative public payload only after the runtime
            # has produced its scope-bound approval id, key set and arguments.
            for approval_request in result.approval_requests:
                if _approval_event_key(approval_request) in emitted_approval_keys:
                    continue
                yield _sse_data({"type": "approval:required", "data": approval_request})
                yield _activity(
                    "等待审批",
                    f"调用 {approval_request.get('tool') or '工具'}，等待你的确认",
                    kind="info",
                    step_id="executing",
                )

            if planning_started:
                yield _sse_data({"type": "step:completed", "data": {"stepId": "analyzing", "status": "completed"}})
            if executing_started:
                yield _sse_data(
                    {
                        "type": "step:completed",
                        "data": {
                            "stepId": "executing",
                            "status": "error" if executing_failed else "completed",
                            "detail": "工具与子智能体执行完成" if not executing_failed else "执行过程中出现错误",
                        },
                    }
                )
            yield _sse_data(
                {
                    "type": "step:started",
                    "data": {
                        "stepId": "summarizing",
                        "label": "整理回复",
                        "description": "汇总结果并生成最终回答",
                    },
                }
            )
            yield _activity("整理回复", "正在汇总执行结果并输出最终回答", step_id="summarizing")

            # 文本已通过流式 chunk 实时推送，无需再次发送
            # 如果收尾轮没有推送过文本（如预算截断 notice、fallback 场景），这里兜底发送；
            # 判据是"未降级字符数"而非"推送过任意文本"——工具轮叙述不算数
            if result.content and _streamed_uncollected_chars == 0:
                for chunk in _chunk_text(result.content):
                    yield _sse_data({"type": "chunk", "data": {"text": chunk}})

            yield _sse_data({"type": "step:completed", "data": {"stepId": "summarizing", "status": "completed"}})

            payload = result.model_dump(by_alias=True)
            yield _sse_data(
                {
                    "type": "done",
                    "data": {
                        "conversationId": payload.get("conversationId"),
                        "surface": payload.get("surface"),
                        "status": payload.get("status"),
                        "totalTime": int((time.time() - started_at) * 1000),
                        "toolCalls": payload.get("toolCalls", []),
                        "citations": payload.get("citations", []),
                        "workflowDiff": payload.get("workflowDiff", {}),
                        "workflow": payload.get("workflow"),
                        "approvalRequests": payload.get("approvalRequests", []),
                        "selectedSkill": payload.get("selectedSkill"),
                        "loadedSkills": payload.get("loadedSkills", []),
                        "skillExecutions": payload.get("skillExecutions", []),
                        "errors": payload.get("errors", []),
                    },
                }
            )
        except asyncio.CancelledError:
            abort_signal.abort("client_disconnected")
            # Starlette's disconnect cancellation remains active while this
            # generator unwinds.  Shield the child task and DB cleanup so its
            # checked-out asyncpg connection is returned to the pool.
            with anyio.CancelScope(shield=True):
                if agent_task and not agent_task.done():
                    try:
                        await agent_task
                    except asyncio.CancelledError:
                        pass
                await rollback_session_safely(session)
            logger.info("Agent chat stream cancelled by client disconnect")
            raise
        except ValueError as exc:
            await session.rollback()
            logger.warning("Agent chat stream validation failed: %s", str(exc)[:300])
            yield _sse_data({"type": "error", "data": {"error": str(exc)}})
        except Exception as exc:
            await session.rollback()
            logger.exception("Agent chat stream failed")
            yield _sse_data({"type": "error", "data": {"error": f"对话失败: {str(exc)[:200]}"}})
        finally:
            await close_session_safely(session)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def _chunk_text(text: str, size: int = 12):
    for start in range(0, len(text), size):
        yield text[start : start + size]


def _normalize_native_progress_event(event: dict) -> dict | None:
    """Adapt persisted NativeAgentEvent envelopes to the stable public SSE protocol."""
    event_type = event.get("type")
    phase = event.get("phase")
    detail = event.get("detail") if isinstance(event.get("detail"), dict) else {}
    if event_type == "model":
        if phase == "streaming":
            # 19/FR-6 token 流式：映射为既有 model_text_chunk 协议（前端 chunk 帧）。
            delta = str(detail.get("delta") or "")
            return {"type": "model_text_chunk", "text": delta} if delta else None
        if phase == "reasoning":
            # 模型思考（reasoning_content）：独立通道进思考区，不进正文。
            delta = str(detail.get("delta") or "")
            return {"type": "model_reasoning_delta", "text": delta} if delta else None
        if phase == "started":
            return {"type": "model_step_started", "step": detail.get("attempt", 1)}
        if phase == "completed":
            return {
                "type": "model_step_completed",
                "step": detail.get("attempt", 1),
                "tool_calls": detail.get("tool_calls") or [],
            }
    if event_type == "tool":
        if phase == "started":
            return {"type": "tool_started", "tool": event.get("name") or "tool"}
        if phase == "completed":
            ok = event.get("status") == "succeeded" and detail.get("ok", True) is not False
            return {
                "type": "tool_completed",
                "tool": event.get("name") or "tool",
                "ok": ok,
                "summary": detail.get("summary") or "",
                "trace": detail.get("trace") or {},
                # 模块 20 FR-6：工具耗时（毫秒），前端折叠台账行消费；只增字段
                "durationMs": detail.get("duration_ms"),
            }
    if event_type in {"run", "approval"}:
        return None
    return event


def _approval_event_key(event: dict) -> str:
    approval_key = event.get("approvalKey")
    if approval_key:
        return str(approval_key)
    return json.dumps(
        {"tool": event.get("tool"), "arguments": event.get("arguments") or {}},
        ensure_ascii=False,
        sort_keys=True,
    )


def _sse_data(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _activity(title: str, detail: str, *, kind: str = "info", step_id: str | None = None) -> str:
    return _sse_data(
        {
            "type": "activity",
            "data": {
                "title": title,
                "detail": detail,
                "kind": kind,
                "stepId": step_id or "",
                "timestamp": int(time.time() * 1000),
            },
        }
    )
