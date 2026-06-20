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
from app.services import workflow_service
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

    # 生成工作流（复用现有逻辑）
    session = session_factory.create_session()
    try:
        workflow = await workflow_service.generate_workflow(
            body.prompt, model_config=config, session=session
        )
        await session.commit()
    except Exception as e:
        await session.rollback()
        yield _sse_event("error", {"error": str(e)})
        yield "data: [DONE]\n\n"
        return
    finally:
        await session.close()

    gen_time_ms = int((time.time() - start_time) * 1000)

    # 事件1：工作流数据（画布立即更新）
    yield _sse_event("workflow", {
        "workflow": workflow,
        "generationTime": gen_time_ms,
    })

    # 事件2：解释文本（逐块推送实现流式效果）
    node_count = len(workflow.get("nodes", []))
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
        await asyncio.sleep(0.05)  # 模拟流式延迟
        yield _sse_event("chunk", {"text": chunk})

    # 事件3：完成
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
