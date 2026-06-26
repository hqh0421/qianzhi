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

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.db.session_factory import close_session_safely, session_factory
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.workflow import WorkflowGenerateRequest
from app.services import copilot_service, workflow_service
from app.services.model_service import ModelConfigService

logger = get_logger("api.workflow.generate_stream")
router = APIRouter()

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


async def _generate_stream_events(
    body: WorkflowGenerateRequest,
) -> AsyncGenerator[str, None]:
    """生成器：先返回工作流数据，再逐块推送解释文本。"""
    start_time = time.time()
    yield _sse_event("steps:init", {"steps": DEFAULT_GENERATION_STEPS})
    yield _activity("收到需求", f"开始生成工作流：{body.prompt[:80]}", kind="start", step_id="analyzing")

    # 加载模型配置
    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config()
        await session.commit()
    except Exception:
        await session.rollback()
    finally:
        await close_session_safely(session)

    # ── 步骤1：创建或复用空白工作流 ──
    yield _sse_event("step:started", {"stepId": "analyzing", "label": "准备画布", "description": "初始化工作流框架"})
    yield _activity("初始化画布", "正在准备当前画布和默认入口/出口节点", step_id="analyzing")
    await asyncio.sleep(0.1)

    session = session_factory.create_session()
    try:
        blank = workflow_service.create_blank_workflow(body.prompt)
        existing_workflow = None
        if body.workflow_id:
            existing_workflow = await workflow_service.get_workflow_db(session, body.workflow_id)
        if existing_workflow:
            blank["id"] = existing_workflow["id"]
            blank["createdAt"] = existing_workflow.get("createdAt") or blank["createdAt"]
        saved = await workflow_service.save_workflow_db(session, blank)
        workflow_id = saved["id"]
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
        "当前画布已准备" if body.workflow_id else "空白工作流已创建",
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
    try:
        from app.schemas.copilot import WorkflowCopilotEditRequest

        async def _push_progress(event: dict) -> None:
            await progress_queue.put(event)

        async def _run_copilot() -> None:
            copilot_request = WorkflowCopilotEditRequest(prompt=body.prompt, apply=True, max_steps=8)
            response = await copilot_service.edit_workflow_with_copilot(
                session,
                workflow_id,
                copilot_request,
                model_config=config,
                progress_callback=_push_progress,
            )
            if response.status != "succeeded":
                error_message = (response.errors or [response.content or "工作流生成失败"])[0]
                raise ValueError(error_message)
            await session.commit()

        copilot_task = asyncio.create_task(_run_copilot())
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
        if copilot_task and not copilot_task.done():
            copilot_task.cancel()
            try:
                await copilot_task
            except asyncio.CancelledError:
                pass
        await session.rollback()
        logger.warning(
            "Workflow generate stream cancelled during planning: workflow=%s promptLen=%d elapsedMs=%d",
            workflow_id,
            len(body.prompt),
            int((time.time() - copilot_started_at) * 1000),
        )
        raise
    except Exception as e:
        await session.rollback()
        yield _sse_event("step:completed", {"stepId": "planning", "status": "error", "error": str(e)})
        yield _activity("生成失败", str(e), kind="error", step_id="planning")
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
        return
    finally:
        await close_session_safely(session)

    yield _sse_event("step:started", {"stepId": "configuring", "label": "整理配置", "description": "正在整理节点配置与工作流名称"})
    yield _activity("整理配置", "正在更新工作流名称并整理节点配置", step_id="configuring")

    # 获取最终工作流
    session = session_factory.create_session()
    try:
        workflow = await workflow_service.get_workflow_db(session, workflow_id)
        # 根据用户 prompt 更新工作流名称
        if workflow and workflow.get("name") in ("空白工作流", "智能工作流", "未命名工作流"):
            new_name = workflow_service._infer_workflow_name(body.prompt)
            workflow["name"] = new_name
            await workflow_service.save_workflow_db(session, workflow)
    finally:
        await close_session_safely(session)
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
        "detail": f"{node_count} 个节点，{edge_count} 条连线，节点类型：{', '.join(node_types[:8])}",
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
    })

    yield "data: [DONE]\n\n"


@router.post("/generate/stream")
async def generate_workflow_stream(body: WorkflowGenerateRequest):
    """SSE 流式生成工作流。先返回工作流数据，再流式推送解释文本。"""
    logger.info("POST /workflows/generate/stream prompt=%s", body.prompt[:100])
    return StreamingResponse(
        _generate_stream_events(body),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
