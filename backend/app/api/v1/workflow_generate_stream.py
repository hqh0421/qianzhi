"""工作流生成 SSE 流式端点。

工作流生成完成后，逐句推送解释文本，实现对话流式输出效果。
- 事件1: workflow — 工作流数据（画布立即更新）
- 事件2~N: chunk — 解释文本片段
- 事件N+1: done — 完成
"""

import asyncio
import json
import time
from typing import AsyncGenerator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.core.agent.abort import AbortManager, AbortSignal
from app.core.workflow.guardrails import validate_workflow_for_persistence
from app.db.session_factory import close_session_safely, session_factory
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.agent_chat import AgentChatRequest
from app.schemas.copilot import WorkflowCopilotEditRequest
from app.schemas.workflow import WorkflowGenerateRequest
from app.services import agent_chat_service, workflow_service
from app.services.copilot_service import edit_workflow_with_copilot
from app.services.model_service import ModelConfigService

logger = get_logger("api.workflow.generate_stream")
router = APIRouter(dependencies=[Depends(current_workspace_context)])

DEFAULT_GENERATION_STEPS = [
    {"stepId": "analyzing", "label": "创建工作流", "description": "初始化工作流框架", "status": "pending"},
    {"stepId": "planning", "label": "分析需求", "description": "识别目标和所需节点", "status": "pending"},
    {"stepId": "building", "label": "应用结构", "description": "添加节点并连接主路径", "status": "pending"},
    {"stepId": "configuring", "label": "整理配置", "description": "整理节点配置和工作流名称", "status": "pending"},
    {"stepId": "validating", "label": "校验结果", "description": "检查连线与出口是否合法", "status": "pending"},
]

def _sse_event(event_type: str, data: dict) -> str:
    payload = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
    return f"data: {payload}\n\n"


def _activity(title: str, detail: str, *, kind: str = "info", step_id: str | None = None) -> str:
    payload = {
        "title": title,
        "detail": detail,
        "kind": kind,
        "stepId": step_id or "",
        "timestamp": int(time.time() * 1000),
    }
    logger.info(
        "Workflow generate activity: step=%s kind=%s title=%s detail=%s",
        step_id or "-",
        kind,
        title,
        safe_log_preview(detail, 240),
    )
    return _sse_event("activity", payload)


def _split_into_chunks(text: str, chunk_size: int = 15) -> list[str]:
    """将文本按句子/短语分割成小块，用于逐块推送。"""
    import re
    # 按中文句号、分号、换行分句
    sentences = re.split(r'([。；\n])', text)
    chunks = []
    current = ""
    for part in sentences:
        current += part
        if len(current) >= chunk_size or part in ('。', '；', '\n'):
            if current.strip():
                chunks.append(current)
            current = ""
    if current.strip():
        chunks.append(current)
    return chunks if chunks else [text]


async def _prepare_generation_workflow(
    session,
    body: WorkflowGenerateRequest,
    workspace_id: str,
) -> tuple[dict, bool]:
    """Return the current workflow unchanged, or create a new blank workflow.

    A generation request with ``workflowId`` is an edit baseline, never a
    request to replace that workflow with a blank start/end graph.
    """
    if body.workflow_id:
        existing = await workflow_service.get_workflow_db(session, body.workflow_id, tenant_id=workspace_id)
        if not existing:
            raise ValueError(f"工作流 {body.workflow_id} 不存在")
        return existing, True

    blank = workflow_service.create_blank_workflow(body.prompt)
    return await workflow_service.save_workflow_db(session, blank, tenant_id=workspace_id), False


async def _discard_new_generation_workflow(workflow_id: str, workspace_id: str) -> None:
    """Remove a newly-created generation baseline after abort or failure.

    Existing workflows are never passed to this helper.  A separate session is
    required because the Copilot session has already been rolled back or may be
    in cancellation cleanup.  Failure to clean up must not hide the original
    generation error.
    """
    cleanup_session = session_factory.create_session()
    try:
        deleted = await workflow_service.delete_workflow_db(
            cleanup_session,
            workflow_id,
            tenant_id=workspace_id,
        )
        await cleanup_session.commit()
        logger.info(
            "Discarded failed workflow generation baseline: workflow=%s deleted=%s",
            workflow_id,
            deleted,
        )
    except Exception as cleanup_error:
        await cleanup_session.rollback()
        logger.warning(
            "Failed to discard workflow generation baseline: workflow=%s error=%s",
            workflow_id,
            safe_log_preview(str(cleanup_error), 240),
        )
    finally:
        await close_session_safely(cleanup_session)


def _build_generation_agent_request(
    body: WorkflowGenerateRequest,
    workflow_id: str,
    workspace_id: str,
) -> AgentChatRequest:
    """Preserve the public generation policy when entering the Copilot branch."""
    return AgentChatRequest(
        surface="workflow_copilot",
        prompt=body.prompt,
        workflowId=workflow_id,
        workspaceId=workspace_id,
        apply=body.apply,
        dryRun=body.dry_run,
        maxSteps=body.max_steps,
    )


async def _generate_stream_events(
    body: WorkflowGenerateRequest,
    workspace_id: str,
    actor_user_id: str | None = None,
) -> AsyncGenerator[str, None]:
    """生成器：先返回工作流数据，再逐块推送解释文本。"""
    start_time = time.time()
    yield _activity("收到需求", f"开始生成工作流：{body.prompt[:80]}", kind="start", step_id="analyzing")

    # 加载模型配置
    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(workspace_id)
        await session.commit()
    except Exception:
        await session.rollback()
    finally:
        await close_session_safely(session)

    # ── 步骤1：创建新图或加载已有图 ──
    yield _sse_event("step:started", {"stepId": "analyzing", "label": "准备画布", "description": "初始化工作流框架"})
    yield _activity("初始化画布", "正在准备当前画布和默认入口/出口节点", step_id="analyzing")
    await asyncio.sleep(0.1)

    session = session_factory.create_session()
    try:
        prepared_workflow, reused_existing = await _prepare_generation_workflow(session, body, workspace_id)
        workflow_id = prepared_workflow["id"]
        await session.commit()
    except Exception as e:
        await session.rollback()
        yield _sse_event("step:completed", {"stepId": "analyzing", "status": "error", "error": str(e)})
        yield _activity("初始化失败", str(e), kind="error", step_id="analyzing")
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
        return
    finally:
        await close_session_safely(session)

    yield _sse_event("step:completed", {"stepId": "analyzing", "status": "completed"})
    yield _activity(
        "当前画布已加载" if reused_existing else "空白工作流已创建",
        f"工作流 ID：{workflow_id}",
        kind="success",
        step_id="analyzing",
    )

    # ── 步骤2：LLM Tool Calling 填充节点 ──
    yield _sse_event("step:started", {"stepId": "planning", "label": "规划节点", "description": "LLM 分析需求并选择节点"})
    yield _activity("开始分析需求", "Agent 正在读取需求并推理需要哪些节点与路径", step_id="planning")
    await asyncio.sleep(0.05)

    session = session_factory.create_session()
    copilot_task = None
    copilot_started_at = time.time()
    progress_queue: asyncio.Queue[dict] = asyncio.Queue()
    planning_done = False
    building_started = False
    building_failed = False
    response = None
    try:
        async def _push_progress(event: dict) -> None:
            await progress_queue.put(event)

        abort_signal = AbortSignal()

        async def _run_copilot() -> None:
            nonlocal response
            response = await agent_chat_service.execute_agent_chat(
                session,
                _build_generation_agent_request(body, workflow_id, workspace_id),
                model_config=config,
                progress_callback=_push_progress,
                abort_signal=abort_signal,
                trusted_actor_id=actor_user_id,
            )
            if response.status == "aborted":
                return  # 被取消，不抛异常
            if response.status != "succeeded":
                error_message = (response.errors or [response.content or "工作流生成失败"])[0]
                raise ValueError(error_message)

            # edit_workflow 已在单次工具事务内完成 targeted autolayout 与持久化；
            # 外层禁止再次全图布局，避免预览/确认位置漂移。
            await session.commit()

        copilot_task = asyncio.create_task(_run_copilot())
        abort_manager = AbortManager.get_instance()
        abort_manager.register(copilot_task, abort_signal, workflow_id=workflow_id)
        heartbeat_index = 0
        while not copilot_task.done():
            try:
                event = await asyncio.wait_for(progress_queue.get(), timeout=5)
            except asyncio.TimeoutError:
                heartbeat_index += 1
                elapsed_ms = int((time.time() - copilot_started_at) * 1000)
                yield _sse_event("heartbeat", {
                    "stepId": "building" if building_started else "planning",
                    "elapsedMs": elapsed_ms,
                    "message": "正在应用节点与连线" if building_started else "正在分析需求并规划节点",
                    "heartbeatIndex": heartbeat_index,
                })
                yield _activity(
                    "持续处理中",
                    "正在应用节点与连线" if building_started else "模型仍在分析需求，请稍候",
                    kind="heartbeat",
                    step_id="building" if building_started else "planning",
                )
                continue

            event_type = event.get("type")
            if event_type == "model_step_started":
                yield _sse_event("step:updated", {
                    "stepId": "planning",
                    "detail": f"第 {event.get('step', 1)} 轮分析中，正在推理所需节点和路径",
                    "status": "running",
                })
                yield _activity(
                    f"第 {event.get('step', 1)} 轮分析",
                    "模型正在思考工作流结构和关键节点",
                    step_id="planning",
                )
            elif event_type == "model_step_completed":
                tool_calls = event.get("toolCalls") or []
                detail = "模型已完成本轮分析"
                if tool_calls:
                    detail = f"模型已规划下一步动作：{', '.join(str(name) for name in tool_calls)}"
                yield _sse_event("step:updated", {
                    "stepId": "planning",
                    "detail": detail,
                    "status": "running",
                })
                content_preview = str(event.get("contentPreview") or "").strip()
                if content_preview:
                    yield _activity("模型输出", content_preview, kind="analysis", step_id="planning")
            elif event_type == "model_text_chunk":
                # 流式文本 chunk：runtime token-by-token 推送的文本片段
                text = str(event.get("text") or "")
                if text:
                    yield _sse_event("chunk", {"text": text})
            elif event_type == "tool_started":
                tool_name = str(event.get("tool") or "")
                if tool_name == "edit_workflow":
                    if not planning_done:
                        yield _sse_event("step:completed", {"stepId": "planning", "status": "completed", "detail": "已完成节点规划，开始落图"})
                        planning_done = True
                        yield _activity("规划完成", "开始把分析结果应用到画布", kind="success", step_id="planning")
                    if not building_started:
                        yield _sse_event("step:started", {"stepId": "building", "label": "应用结构", "description": "正在添加节点、生成连线并修正分支出口"})
                        building_started = True
                        yield _activity("开始编辑节点", "正在新增节点、连接主路径并处理分支出口", step_id="building")
                    else:
                        yield _sse_event("step:updated", {"stepId": "building", "detail": "继续应用工作流编辑操作", "status": "running"})
                    yield _activity("调用 edit_workflow", "正在批量编辑工作流结构", step_id="building")
                else:
                    yield _sse_event("step:updated", {
                        "stepId": "planning",
                        "detail": f"正在调用 {tool_name} 获取上下文",
                        "status": "running",
                    })
                    yield _activity(f"调用 {tool_name}", "正在获取补充上下文", step_id="planning")
            # ── 子智能体事件 ──
            elif event_type == "subagent_started":
                agent_name = str(event.get("name") or "")
                task = str(event.get("task") or "")
                yield _sse_event("subagent:started", {
                    "spanId": event.get("spanId"),
                    "name": agent_name,
                    "task": task,
                })
                yield _activity(
                    f"启动 {agent_name} 子智能体",
                    task,
                    kind="subagent",
                    step_id="building",
                )
            elif event_type == "subagent_model_step":
                agent_name = str(event.get("name") or "")
                step_num = event.get("step", 0)
                max_steps = event.get("maxSteps", 0)
                tool_calls = event.get("toolCalls") or []
                duration_ms = event.get("durationMs", 0)
                detail = f"第 {step_num}/{max_steps} 步"
                if tool_calls:
                    detail += f"，调用: {', '.join(str(n) for n in tool_calls)}"
                yield _sse_event("subagent:model_step", {
                    "spanId": event.get("spanId"),
                    "name": agent_name,
                    "step": step_num,
                    "maxSteps": max_steps,
                    "toolCalls": tool_calls,
                    "durationMs": duration_ms,
                })
                yield _activity(
                    f"{agent_name} 分析中",
                    detail,
                    kind="subagent",
                    step_id="building",
                )
            elif event_type == "subagent_strategy_selected":
                selected = str(event.get("selected") or "react")
                yield _sse_event("subagent:strategy_selected", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "requested": event.get("requested"),
                    "selected": selected,
                    "score": event.get("score", 0),
                    "signals": event.get("signals") or [],
                    "reason": event.get("reason"),
                })
                yield _activity(
                    f"{event.get('name')} 选择执行策略",
                    "Plan-and-Execute" if selected == "plan_and_execute" else "ReAct（低延迟）",
                    kind="analysis",
                    step_id="building",
                )
            elif event_type in {"subagent_plan_created", "subagent_replanned"}:
                replanned = event_type == "subagent_replanned"
                yield _sse_event("subagent:replanned" if replanned else "subagent:plan_created", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "stepCount": event.get("stepCount", 0),
                    "replanCount": event.get("replanCount", 0),
                    "source": event.get("source"),
                })
                yield _activity(
                    f"{event.get('name')} {'修订' if replanned else '生成'}执行计划",
                    f"共 {event.get('stepCount', 0)} 步",
                    kind="analysis",
                    step_id="building",
                )
            elif event_type == "subagent_tool_started":
                agent_name = str(event.get("name") or "")
                tool_name = str(event.get("tool") or "")
                yield _sse_event("subagent:tool_started", {
                    "spanId": event.get("spanId"),
                    "name": agent_name,
                    "tool": tool_name,
                })
                yield _activity(
                    f"{agent_name} 调用 {tool_name}",
                    "正在执行...",
                    kind="tool",
                    step_id="building",
                )
            elif event_type == "subagent_tool_completed":
                agent_name = str(event.get("name") or "")
                tool_name = str(event.get("tool") or "")
                ok = bool(event.get("ok"))
                summary = str(event.get("summary") or "")
                duration_ms = event.get("durationMs", 0)
                yield _sse_event("subagent:tool_completed", {
                    "spanId": event.get("spanId"),
                    "name": agent_name,
                    "tool": tool_name,
                    "ok": ok,
                    "summary": summary,
                    "durationMs": duration_ms,
                })
                yield _activity(
                    f"{tool_name} {'完成' if ok else '失败'}",
                    summary or f"{tool_name} 已{'成功' if ok else '失败'}",
                    kind="success" if ok else "error",
                    step_id="building",
                )
            elif event_type == "subagent_completed":
                agent_name = str(event.get("name") or "")
                ok = bool(event.get("ok"))
                tool_count = event.get("toolCallCount", 0)
                duration_ms = event.get("durationMs", 0)
                yield _sse_event("subagent:completed", {
                    "spanId": event.get("spanId"),
                    "name": agent_name,
                    "ok": ok,
                    "toolCallCount": tool_count,
                    "durationMs": duration_ms,
                    "executionStrategy": event.get("executionStrategy"),
                    "strategyScore": event.get("strategyScore", 0),
                    "planStepCount": event.get("planStepCount", 0),
                    "replanCount": event.get("replanCount", 0),
                })
                yield _activity(
                    f"{agent_name} 子智能体{'完成' if ok else '失败'}",
                    f"执行了 {tool_count} 个工具，耗时 {duration_ms}ms",
                    kind="success" if ok else "error",
                    step_id="building",
                )
            elif event_type == "tool_completed":
                tool_name = str(event.get("tool") or "")
                summary = str(event.get("summary") or "")
                ok = bool(event.get("ok"))
                if tool_name == "edit_workflow":
                    yield _sse_event("step:updated", {
                        "stepId": "building",
                        "detail": summary or ("工作流编辑已完成" if ok else "工作流编辑失败"),
                        "status": "running" if ok else "error",
                    })
                    if not ok:
                        building_failed = True
                    yield _activity(
                        "节点编辑结果",
                        summary or ("工作流编辑已完成" if ok else "工作流编辑失败"),
                        kind="success" if ok else "error",
                        step_id="building",
                    )
                else:
                    yield _sse_event("step:updated", {
                        "stepId": "planning",
                        "detail": summary or f"{tool_name} 已返回结果",
                        "status": "running" if ok else "error",
                    })
                    yield _activity(
                        f"{tool_name} 返回结果",
                        summary or f"{tool_name} 已完成",
                        kind="success" if ok else "error",
                        step_id="planning",
                    )
        await copilot_task
        if not planning_done:
            yield _sse_event("step:completed", {"stepId": "planning", "status": "completed"})
            yield _activity("需求分析完成", "已明确流程结构和节点组合", kind="success", step_id="planning")
        if building_started:
            yield _sse_event("step:completed", {"stepId": "building", "status": "error" if building_failed else "completed"})
            yield _activity(
                "结构编辑完成" if not building_failed else "结构编辑结束",
                "节点和连线已更新到画布" if not building_failed else "结构编辑过程中出现错误",
                kind="success" if not building_failed else "error",
                step_id="building",
            )
    except asyncio.CancelledError:
        # SSE 断开时通过 abort signal 优雅停止（全软停，对齐 Sim abort 机制）
        abort_signal.abort("client_disconnected")
        if copilot_task and not copilot_task.done():
            await copilot_task
        await session.rollback()
        if not reused_existing:
            await _discard_new_generation_workflow(workflow_id, workspace_id)
        logger.warning(
            "Workflow generate stream cancelled: workflow=%s promptLen=%d elapsedMs=%d",
            workflow_id,
            len(body.prompt),
            int((time.time() - copilot_started_at) * 1000),
        )
        raise
    except Exception as e:
        await session.rollback()
        if not reused_existing:
            await _discard_new_generation_workflow(workflow_id, workspace_id)
        yield _sse_event("step:completed", {"stepId": "planning", "status": "error", "error": str(e)})
        yield _activity("生成失败", str(e), kind="error", step_id="planning")
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
        return
    finally:
        abort_manager.unregister(workflow_id=workflow_id)
        await close_session_safely(session)

    # 检查是否被 abort 取消
    if abort_signal.is_aborted:
        if not reused_existing:
            await _discard_new_generation_workflow(workflow_id, workspace_id)
        yield _sse_event("aborted", {"reason": abort_signal.reason, "workflowId": workflow_id})
        yield "data: [DONE]\n\n"
        return

    yield _sse_event("step:started", {"stepId": "configuring", "label": "整理配置", "description": "正在整理节点配置与工作流名称"})
    yield _activity("整理配置", "正在更新工作流名称并整理节点配置", step_id="configuring")

    # 获取最终工作流；预览模式不能重新从数据库加载空白基线。
    session = session_factory.create_session()
    configuration_error: Exception | None = None
    workflow = None
    validation_report = None
    try:
        workflow = response.workflow if body.dry_run and response else None
        if workflow is None:
            workflow = await workflow_service.get_workflow_db(session, workflow_id, tenant_id=workspace_id)
        if workflow is None:
            raise ValueError(f"工作流 {workflow_id} 不存在")
        # 根据用户 prompt 更新工作流名称（匹配所有通用名称前缀，含带编号的变体如"空白工作流 3"）
        _blank_name = workflow.get("name", "") if workflow else ""
        if not body.dry_run and (
            _blank_name in ("空白工作流", "智能工作流", "未命名工作流")
            or _blank_name.startswith(("空白工作流 ", "智能工作流 ", "未命名工作流 "))
        ):
            new_name = workflow_service._infer_workflow_name(body.prompt)
            workflow["name"] = new_name
            await workflow_service.save_workflow_db(session, workflow, tenant_id=workspace_id)
        validation_report = validate_workflow_for_persistence(workflow)
        if not body.dry_run:
            await session.commit()
    except Exception as error:
        await session.rollback()
        configuration_error = error
    finally:
        await close_session_safely(session)
    if configuration_error is not None:
        if not reused_existing:
            await _discard_new_generation_workflow(workflow_id, workspace_id)
        yield _sse_event(
            "step:completed",
            {"stepId": "configuring", "status": "error", "error": str(configuration_error)},
        )
        yield _activity("配置校验失败", str(configuration_error), kind="error", step_id="configuring")
        yield _sse_event("error", {"error": str(configuration_error)})
        yield "data: [DONE]\n\n"
        return
    yield _sse_event("step:completed", {"stepId": "configuring", "status": "completed", "detail": workflow.get("name", "工作流")})
    yield _activity("配置整理完成", workflow.get("name", "工作流"), kind="success", step_id="configuring")

    gen_time_ms = int((time.time() - start_time) * 1000)
    node_count = len(workflow.get("nodes", []))
    edge_count = len(workflow.get("edges", []))

    yield _sse_event("step:started", {"stepId": "validating", "label": "校验工作流", "description": "检查节点连接与配置完整性"})
    yield _activity("开始校验", "检查节点数量、连线和分支出口是否合法", step_id="validating")
    node_types = [n.get("type", "unknown") for n in workflow.get("nodes", [])]
    yield _sse_event("step:completed", {
        "stepId": "validating",
        "status": "completed",
        "detail": (
            f"{validation_report['nodeCount']} 个节点，"
            f"{validation_report['edgeCount']} 条连线，"
            f"节点类型：{', '.join(node_types[:8])}"
        ),
    })
    yield _activity(
        "校验通过",
        f"共生成 {node_count} 个节点、{edge_count} 条连线",
        kind="success",
        step_id="validating",
    )

    # 事件：工作流数据（画布立即更新）
    yield _sse_event("workflow", {
        "workflow": workflow,
        "generationTime": gen_time_ms,
        "workflowPreviewId": response.workflow_preview_id if body.dry_run and response else None,
        "workflowPreview": response.workflow_preview if body.dry_run and response else None,
        "status": response.status if response else "succeeded",
    })
    yield _activity("工作流已上画布", "你现在可以直接查看节点并继续调整", kind="success", step_id="validating")

    # 事件：解释文本（逐块推送实现流式效果）
    explanation = (
        f"已为你生成「{workflow.get('name', '工作流')}」，包含 {node_count} 个节点。\n\n"
        f"**节点概览：**\n"
    )
    for i, node in enumerate(workflow.get("nodes", [])[:10], 1):
        explanation += f"{i}. **{node.get('title', '节点')}** — {node.get('type', 'unknown')}\n"
    if node_count > 10:
        explanation += f"...还有 {node_count - 10} 个节点\n"
    explanation += "\n你可以点击画布查看节点详情，或继续告诉我需要修改的地方。"

    chunks = _split_into_chunks(explanation, chunk_size=20)
    for chunk in chunks:
        await asyncio.sleep(0.05)
        yield _sse_event("chunk", {"text": chunk})

    # 完成
    yield _sse_event("done", {
        "totalTime": int((time.time() - start_time) * 1000),
        "workflowPreviewId": response.workflow_preview_id if body.dry_run and response else None,
        "workflowPreview": response.workflow_preview if body.dry_run and response else None,
        "status": response.status if response else "succeeded",
    })

    yield "data: [DONE]\n\n"


async def _edit_stream_events(
    workflow_id: str,
    body: WorkflowCopilotEditRequest,
    workspace_id: str,
    actor_user_id: str | None = None,
) -> AsyncGenerator[str, None]:
    _EDIT_STEPS = [
        {"stepId": "analyzing", "label": "读取上下文", "description": "读取当前工作流和会话历史", "status": "pending"},
        {"stepId": "planning", "label": "分析修改", "description": "理解本轮指令并规划工具调用", "status": "pending"},
        {"stepId": "building", "label": "应用修改", "description": "调用工具更新节点和连线", "status": "pending"},
        {"stepId": "configuring", "label": "整理结果", "description": "整理本轮修改摘要和最新工作流", "status": "pending"},
        {"stepId": "validating", "label": "同步结果", "description": "返回最新工作流和助手回复", "status": "pending"},
    ]
    start_time = time.time()
    yield _activity("收到修改指令", body.prompt[:120], kind="start", step_id="analyzing")
    await asyncio.sleep(0.05)

    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config(workspace_id)
        await session.commit()
    except Exception:
        await session.rollback()
    finally:
        await close_session_safely(session)

    yield _sse_event("step:started", {"stepId": "analyzing", "label": "读取上下文", "description": "准备当前工作流和会话历史"})
    await asyncio.sleep(0.05)
    session = session_factory.create_session()
    agent_session = session_factory.create_session()
    copilot_task = None
    abort_manager = None
    progress_queue: asyncio.Queue[dict] = asyncio.Queue()
    copilot_started_at = time.time()
    planning_done = False
    building_started = False
    building_failed = False
    configuring_started = False
    streamed_any_text = False
    response = None

    try:
        workflow = await workflow_service.get_workflow_db(session, workflow_id, tenant_id=workspace_id)
        if not workflow:
            raise ValueError(f"工作流 {workflow_id} 不存在")
        # 会话解析和用户消息持久化由 copilot service 统一负责。重复解析会把
        # 同一条用户指令写入两遍，并让流式入口偏离主页面 Agent 的单入口模型。
        yield _sse_event("step:completed", {"stepId": "analyzing", "status": "completed", "detail": workflow.get("name", "工作流")})
        yield _activity("上下文已就绪", f"{len(workflow.get('nodes', []))} 个节点，{len(workflow.get('edges', []))} 条连线", kind="success", step_id="analyzing")
        yield _sse_event("step:started", {"stepId": "planning", "label": "分析修改", "description": "Agent 正在分析本轮修改意图"})

        async def _push_progress(event: dict) -> None:
            await progress_queue.put(event)

        abort_signal = AbortSignal()

        async def _run_copilot():
            return await edit_workflow_with_copilot(
                agent_session,
                workflow_id,
                WorkflowCopilotEditRequest(
                    prompt=body.prompt,
                    workspace_id=workspace_id,
                    conversation_id=body.conversation_id,
                    apply=body.apply,
                    dry_run=body.dry_run,
                    max_steps=body.max_steps,
                ),
                model_config=config,
                progress_callback=_push_progress,
                abort_signal=abort_signal,
                trusted_actor_id=actor_user_id,
            )

        copilot_task = asyncio.create_task(_run_copilot())
        abort_manager = AbortManager.get_instance()
        abort_manager.register(
            copilot_task, abort_signal,
            workflow_id=workflow_id,
            conversation_id=body.conversation_id,
        )
        heartbeat_index = 0

        def _start_building(detail: str) -> list[str]:
            nonlocal planning_done, building_started
            events: list[str] = []
            if not planning_done:
                planning_done = True
                events.append(_sse_event("step:completed", {"stepId": "planning", "status": "completed", "detail": "已完成修改规划"}))
                events.append(_activity("规划完成", "开始调用工具应用修改", kind="success", step_id="planning"))
            if not building_started:
                building_started = True
                events.append(_sse_event("step:started", {"stepId": "building", "label": "应用修改", "description": "正在更新工作流结构"}))
            events.append(_sse_event("step:updated", {"stepId": "building", "detail": detail, "status": "running"}))
            return events

        while not copilot_task.done() or not progress_queue.empty():
            try:
                # 对齐主页面 Agent：低频心跳避免大量 SSE/React 更新淹没
                # 真正的模型、子智能体和工具事件。
                event = await asyncio.wait_for(progress_queue.get(), timeout=5)
            except asyncio.TimeoutError:
                if copilot_task.done():
                    break
                heartbeat_index += 1
                step_id = "building" if building_started else "planning"
                message = "正在应用工作流修改" if building_started else "正在分析修改意图"
                yield _sse_event("heartbeat", {
                    "stepId": step_id,
                    "elapsedMs": int((time.time() - copilot_started_at) * 1000),
                    "message": message,
                    "heartbeatIndex": heartbeat_index,
                })
                yield _activity("持续处理中", message, kind="heartbeat", step_id=step_id)
                continue

            event_type = event.get("type")
            if event_type == "model_step_started":
                yield _sse_event("step:updated", {
                    "stepId": "planning",
                    "detail": f"第 {event.get('step', 1)} 轮分析中",
                    "status": "running",
                })
                yield _activity(f"第 {event.get('step', 1)} 轮分析", "模型正在结合当前工作流和历史对话规划修改", step_id="planning")
            elif event_type == "model_step_completed":
                tool_calls = event.get("toolCalls") or []
                detail = f"模型已规划下一步动作：{', '.join(str(name) for name in tool_calls)}" if tool_calls else "模型已完成本轮分析"
                yield _sse_event("step:updated", {"stepId": "planning", "detail": detail, "status": "running"})
                content_preview = str(event.get("contentPreview") or "").strip()
                if content_preview:
                    yield _activity("模型输出", content_preview, kind="analysis", step_id="planning")
                if not tool_calls:
                    yield _sse_event("step:updated", {"stepId": "configuring", "status": "running", "detail": "正在整理最终结果"})
                    yield _activity("整理中", "模型已返回结果，正在整理修改摘要", kind="info", step_id="configuring")
            elif event_type == "tool_started":
                tool_name = str(event.get("tool") or "")
                for payload in _start_building("正在执行工作流修改工具"):
                    yield payload
                yield _activity(f"调用 {tool_name}", "正在执行工具", step_id="building")
            elif event_type == "tool_completed":
                tool_name = str(event.get("tool") or "")
                ok = bool(event.get("ok"))
                summary = str(event.get("summary") or "")
                if not ok:
                    building_failed = True
                yield _sse_event("step:updated", {
                    "stepId": "building",
                    "detail": summary or f"{tool_name} 已返回结果",
                    "status": "running" if ok else "error",
                })
                yield _activity(
                    f"{tool_name} {'完成' if ok else '失败'}",
                    summary or f"{tool_name} 已{'成功' if ok else '失败'}",
                    kind="success" if ok else "error",
                    step_id="building",
                )
            elif event_type == "subagent_started":
                for payload in _start_building(f"已委派 {event.get('name')} 子智能体开始处理"):
                    yield payload
                yield _sse_event("subagent:started", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "task": event.get("task"),
                })
                yield _activity(f"启动 {event.get('name')} 子智能体", str(event.get("task") or ""), kind="subagent", step_id="building")
            elif event_type == "subagent_model_step":
                for payload in _start_building(f"{event.get('name')} 子智能体正在分析并规划工具调用"):
                    yield payload
                yield _sse_event("subagent:model_step", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "step": event.get("step"),
                    "maxSteps": event.get("maxSteps"),
                    "toolCalls": event.get("toolCalls") or [],
                    "durationMs": event.get("durationMs", 0),
                })
                detail = f"第 {event.get('step', 0)}/{event.get('maxSteps', 0)} 步"
                tool_calls = event.get("toolCalls") or []
                if tool_calls:
                    detail += f"，调用: {', '.join(str(name) for name in tool_calls)}"
                yield _activity(f"{event.get('name')} 分析中", detail, kind="subagent", step_id="building")
            elif event_type == "subagent_strategy_selected":
                selected = str(event.get("selected") or "react")
                for payload in _start_building(f"{event.get('name')} 已选择执行策略"):
                    yield payload
                yield _sse_event("subagent:strategy_selected", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "requested": event.get("requested"),
                    "selected": selected,
                    "score": event.get("score", 0),
                    "signals": event.get("signals") or [],
                    "reason": event.get("reason"),
                })
                yield _activity(
                    f"{event.get('name')} 选择执行策略",
                    "Plan-and-Execute" if selected == "plan_and_execute" else "ReAct（低延迟）",
                    kind="analysis",
                    step_id="building",
                )
            elif event_type in {"subagent_plan_created", "subagent_replanned"}:
                replanned = event_type == "subagent_replanned"
                for payload in _start_building(f"{event.get('name')} 正在{'修订' if replanned else '生成'}计划"):
                    yield payload
                yield _sse_event("subagent:replanned" if replanned else "subagent:plan_created", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "stepCount": event.get("stepCount", 0),
                    "replanCount": event.get("replanCount", 0),
                    "source": event.get("source"),
                })
                yield _activity(
                    f"{event.get('name')} {'修订' if replanned else '生成'}执行计划",
                    f"共 {event.get('stepCount', 0)} 步",
                    kind="analysis",
                    step_id="building",
                )
            elif event_type == "subagent_tool_started":
                for payload in _start_building(f"{event.get('name')} 正在调用 {event.get('tool')}"):
                    yield payload
                yield _sse_event("subagent:tool_started", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "tool": event.get("tool"),
                })
                yield _activity(f"{event.get('name')} 调用 {event.get('tool')}", "正在执行...", kind="tool", step_id="building")
            elif event_type == "subagent_tool_completed":
                ok = bool(event.get("ok"))
                if not ok:
                    building_failed = True
                yield _sse_event("subagent:tool_completed", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "tool": event.get("tool"),
                    "ok": ok,
                    "summary": event.get("summary"),
                    "durationMs": event.get("durationMs", 0),
                })
                yield _activity(
                    f"{event.get('tool')} {'完成' if ok else '失败'}",
                    str(event.get("summary") or ""),
                    kind="success" if ok else "error",
                    step_id="building",
                )
            elif event_type == "subagent_completed":
                ok = bool(event.get("ok"))
                if not ok:
                    building_failed = True
                yield _sse_event("subagent:completed", {
                    "spanId": event.get("spanId"),
                    "name": event.get("name"),
                    "ok": ok,
                    "toolCallCount": event.get("toolCallCount", 0),
                    "durationMs": event.get("durationMs", 0),
                    "executionStrategy": event.get("executionStrategy"),
                    "strategyScore": event.get("strategyScore", 0),
                    "planStepCount": event.get("planStepCount", 0),
                    "replanCount": event.get("replanCount", 0),
                })
                yield _activity(
                    f"{event.get('name')} 子智能体{'完成' if ok else '失败'}",
                    f"执行了 {event.get('toolCallCount', 0)} 个工具，耗时 {event.get('durationMs', 0)}ms",
                    kind="success" if ok else "error",
                    step_id="building",
                )
            elif event_type == "model_text_chunk":
                # 模型生成时立即转发文本增量，不等工作流结束后再模拟分块。
                text = str(event.get("text") or "")
                if text:
                    streamed_any_text = True
                    yield _sse_event("chunk", {"text": text})

        response = await copilot_task
        if not planning_done:
            yield _sse_event("step:completed", {"stepId": "planning", "status": "completed"})
            yield _activity("分析完成", "已完成修改意图分析", kind="success", step_id="planning")
        if building_started:
            yield _sse_event("step:completed", {
                "stepId": "building",
                "status": "error" if building_failed else "completed",
                "detail": "工作流修改已应用" if not building_failed else "修改过程中出现错误",
            })
            yield _activity(
                "修改已应用" if not building_failed else "修改流程结束",
                "正在整理结果" if not building_failed else "将返回错误信息供前端展示",
                kind="success" if not building_failed else "error",
                step_id="building",
            )

        if response.status == "succeeded":
            await agent_session.commit()
        else:
            await agent_session.rollback()
            error_message = (response.errors or [response.content or "Copilot 修改工作流失败"])[0]
            raise ValueError(error_message)

        workflow = response.workflow or await workflow_service.get_workflow_db(
            session, workflow_id, tenant_id=workspace_id
        )
        logger.info(
            "Workflow edit stream result: workflow=%s status=%s previewId=%s dryRun=%s apply=%s",
            workflow_id,
            response.status,
            response.workflow_preview_id or "-",
            body.dry_run,
            body.apply,
        )
        yield _sse_event("step:updated", {"stepId": "configuring", "status": "running", "detail": "正在整理本轮修改结果"})
        yield _activity("整理修改结果", "正在汇总本轮变更和最新画布状态", step_id="configuring")
        configuring_started = True
        yield _sse_event("step:completed", {
            "stepId": "configuring",
            "status": "completed",
            "detail": workflow.get("name", "工作流"),
        })
        yield _activity("修改结果已整理", workflow.get("name", "工作流"), kind="success", step_id="configuring")
        yield _sse_event("step:started", {"stepId": "validating", "label": "同步结果", "description": "返回最新工作流和助手回复"})
        yield _sse_event("workflow", {
            "workflow": workflow,
            "generationTime": int((time.time() - start_time) * 1000),
            "conversationId": response.conversation_id,
            "workflowDiff": response.workflow_diff,
            "toolCalls": [call.model_dump(by_alias=True) for call in response.tool_calls],
            "workflowPreviewId": response.workflow_preview_id,
            "workflowPreview": response.workflow_preview,
            "status": response.status,
        })
        yield _activity("工作流已同步", "你可以继续追问修改", kind="success", step_id="validating")
        yield _sse_event("step:completed", {"stepId": "validating", "status": "completed", "detail": "画布与对话已同步"})

        if not streamed_any_text:
            for chunk in _split_into_chunks(response.content or "已完成本轮修改。", chunk_size=20):
                yield _sse_event("chunk", {"text": chunk})

        yield _sse_event("done", {
            "totalTime": int((time.time() - start_time) * 1000),
            "conversationId": response.conversation_id,
            "workflowPreviewId": response.workflow_preview_id,
            "workflowPreview": response.workflow_preview,
            "status": response.status,
        })
        yield "data: [DONE]\n\n"
    except asyncio.CancelledError:
        # SSE 断开时通过 abort signal 优雅停止（全软停，对齐 Sim abort 机制）
        abort_signal.abort("client_disconnected")
        if copilot_task and not copilot_task.done():
            await copilot_task
        await agent_session.rollback()
        raise
    except Exception as e:
        await agent_session.rollback()
        if not planning_done:
            yield _sse_event("step:completed", {"stepId": "planning", "status": "error", "error": str(e)})
        if building_started:
            yield _sse_event("step:completed", {"stepId": "building", "status": "error", "error": str(e)})
        if configuring_started:
            yield _sse_event("step:completed", {"stepId": "configuring", "status": "error", "error": str(e)})
        yield _activity("修改失败", str(e), kind="error", step_id="building" if building_started else "planning")
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
    finally:
        if abort_manager is not None:
            abort_manager.unregister(
                workflow_id=workflow_id, conversation_id=body.conversation_id,
            )
        await close_session_safely(session)
        await close_session_safely(agent_session)


@router.post("/generate/stream")
async def generate_workflow_stream(
    body: WorkflowGenerateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """SSE 流式生成/编辑工作流。

    当请求包含 workflow_id 时走编辑路径（复用 generate/stream 的 SSE 代理避免缓冲），
    否则走新建生成路径。
    """
    logger.info(
        "POST /workflows/generate/stream prompt=%s workflowId=%s conversationId=%s",
        body.prompt[:100],
        body.workflow_id or "-",
        body.conversation_id or "-",
    )

    # Deprecated compatibility path:
    # 旧前端通过 /generate/stream + conversationId/workflowId 复用编辑流。
    # 当前主路径已经迁移到 /workflows/{workflow_id}/copilot/edit/stream，
    # 后续在前端全部切换并完成回归后可删除该分支。
    # workflow_id is the source of truth for edit mode.  A conversation is
    # optional on the first turn and is created by the copilot service.  Using
    # conversation_id as the discriminator accidentally routed first-turn
    # edits to the creation flow, which could create a second workflow.
    workspace_id = current_workspace_id()
    if body.workflow_id:
        edit_body = WorkflowCopilotEditRequest(
            prompt=body.prompt,
            workspace_id=workspace_id,
            conversation_id=body.conversation_id,
            apply=body.apply,
            dry_run=body.dry_run,
            max_steps=body.max_steps,
        )
        return StreamingResponse(
            _edit_stream_events(body.workflow_id, edit_body, workspace_id, context.user.id if context.user else None),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return StreamingResponse(
        _generate_stream_events(body, workspace_id, context.user.id if context.user else None),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{workflow_id}/copilot/edit/stream")
async def edit_workflow_stream(
    workflow_id: str,
    body: WorkflowCopilotEditRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.edit")),
    _csrf: None = Depends(require_csrf_token),
):
    """Primary Copilot edit stream endpoint.

    Kept separate from generation so an existing workflow can never enter the
    blank-workflow creation path.
    """
    return StreamingResponse(
        _edit_stream_events(workflow_id, body, current_workspace_id(), context.user.id if context.user else None),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
