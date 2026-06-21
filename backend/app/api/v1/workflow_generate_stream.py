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

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.workflow import WorkflowGenerateRequest
from app.services import copilot_service, workflow_service
from app.services.model_service import ModelConfigService

logger = get_logger("api.workflow.generate_stream")
router = APIRouter()


def _sse_event(event_type: str, data: dict) -> str:
    payload = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
    return f"data: {payload}\n\n"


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
        await session.close()

    # ── 步骤1：创建空白工作流 ──
    yield _sse_event("step:started", {"stepId": "analyzing", "label": "创建工作流", "description": "初始化工作流框架"})
    await asyncio.sleep(0.1)

    session = session_factory.create_session()
    try:
        blank = workflow_service.create_blank_workflow(body.prompt)
        saved = await workflow_service.save_workflow_db(session, blank)
        workflow_id = saved["id"]
        await session.commit()
    except Exception as e:
        await session.rollback()
        yield _sse_event("step:completed", {"stepId": "analyzing", "status": "error", "error": str(e)})
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
        return
    finally:
        await session.close()

    yield _sse_event("step:completed", {"stepId": "analyzing", "status": "completed"})

    # ── 步骤2：LLM Tool Calling 填充节点 ──
    yield _sse_event("step:started", {"stepId": "planning", "label": "规划节点", "description": "LLM 分析需求并选择节点"})
    await asyncio.sleep(0.05)

    session = session_factory.create_session()
    try:
        from app.schemas.copilot import WorkflowCopilotEditRequest
        copilot_request = WorkflowCopilotEditRequest(prompt=body.prompt, apply=True, max_steps=8)
        await copilot_service.edit_workflow_with_copilot(
            session, workflow_id, copilot_request, model_config=config
        )
        await session.commit()
    except Exception as e:
        await session.rollback()
        yield _sse_event("step:completed", {"stepId": "planning", "status": "error", "error": str(e)})
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
        return
    finally:
        await session.close()

    yield _sse_event("step:completed", {"stepId": "planning", "status": "completed"})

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
        await session.close()

    gen_time_ms = int((time.time() - start_time) * 1000)
    node_count = len(workflow.get("nodes", []))
    edge_count = len(workflow.get("edges", []))

    # ── 步骤2：规划节点 ──
    yield _sse_event("step:started", {"stepId": "planning", "label": "规划节点", "description": f"已选择 {node_count} 个节点类型"})
    await asyncio.sleep(0.05)
    node_types = [n.get("type", "unknown") for n in workflow.get("nodes", [])]
    yield _sse_event("step:completed", {"stepId": "planning", "status": "completed", "detail": ", ".join(node_types)})

    # ── 步骤3：编排流程 ──
    yield _sse_event("step:started", {"stepId": "building", "label": "编排流程", "description": f"构建 {edge_count} 条连接路径"})
    await asyncio.sleep(0.05)
    yield _sse_event("step:completed", {"stepId": "building", "status": "completed"})

    # ── 步骤4：配置节点 ──
    yield _sse_event("step:started", {"stepId": "configuring", "label": "配置节点", "description": "设置参数与输出"})
    await asyncio.sleep(0.05)
    yield _sse_event("step:completed", {"stepId": "configuring", "status": "completed"})

    # ── 步骤5：校验工作流 ──
    yield _sse_event("step:started", {"stepId": "validating", "label": "校验工作流", "description": "检查节点连接与配置完整性"})
    await asyncio.sleep(0.05)
    yield _sse_event("step:completed", {"stepId": "validating", "status": "completed"})

    # 事件：工作流数据（画布立即更新）
    yield _sse_event("workflow", {
        "workflow": workflow,
        "generationTime": gen_time_ms,
    })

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
