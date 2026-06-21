"""知识库管理 API（Controller 层：薄路由 + Service 层调用）。"""

import os
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Query
from pydantic import BaseModel

from app.schemas.knowledge import (
    CreateKnowledgeBaseRequest,
    UpdateKnowledgeBaseRequest,
    KnowledgeBaseResponse,
    KnowledgeBaseListResponse,
    KnowledgeDocumentResponse,
    KnowledgeDocumentListResponse,
    CreateManualDocumentRequest,
    UploadDocumentResponse,
    DocumentSegmentResponse,
    DocumentSegmentListResponse,
    UpdateSegmentRequest,
    RetrieveRequest,
    RetrieveResponse,
)
from app.services.knowledge_service import KnowledgeService
from app.libs.logging import get_logger

logger = get_logger("api.knowledge")
router = APIRouter()

# 默认工作区（MVP 简化；后续从 auth context 获取）
DEFAULT_WORKSPACE_ID = "default"

service = KnowledgeService()


# ── Helpers ────────────────────────────────────────────────────────────

def _format_datetime(dt) -> str:
    if dt is None:
        return ""
    return dt.isoformat()


def _kb_to_response(kb) -> KnowledgeBaseResponse:
    return KnowledgeBaseResponse(
        id=kb.id,
        workspace_id=kb.workspace_id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        embedding_provider=kb.embedding_provider,
        indexing_technique=kb.indexing_technique,
        retrieval_config=kb.retrieval_config or {},
        enabled=kb.enabled,
        created_at=_format_datetime(kb.created_at),
        updated_at=_format_datetime(kb.updated_at),
    )


def _doc_to_response(doc) -> KnowledgeDocumentResponse:
    return KnowledgeDocumentResponse(
        id=doc.id,
        knowledge_base_id=doc.knowledge_base_id,
        name=doc.name,
        source_type=doc.source_type,
        status=doc.status,
        word_count=doc.word_count,
        token_count=doc.token_count,
        error_message=doc.error_message,
        enabled=doc.enabled,
        created_at=_format_datetime(doc.created_at),
        updated_at=_format_datetime(doc.updated_at),
    )


def _segment_to_response(seg) -> DocumentSegmentResponse:
    return DocumentSegmentResponse(
        id=seg.id,
        document_id=seg.document_id,
        content=seg.content,
        token_count=seg.token_count,
        keywords=seg.keywords or [],
        hit_count=seg.hit_count,
        enabled=seg.enabled,
        position=seg.position,
        created_at=_format_datetime(seg.created_at),
    )


# ── KnowledgeBase APIs ─────────────────────────────────────────────────

@router.post("", response_model=KnowledgeBaseResponse)
async def create_knowledge_base(req: CreateKnowledgeBaseRequest):
    """创建知识库。"""
    kb = await service.create_kb(DEFAULT_WORKSPACE_ID, req)
    return _kb_to_response(kb)


@router.get("", response_model=KnowledgeBaseListResponse)
async def list_knowledge_bases(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出知识库。"""
    items, total = await service.list_kbs(DEFAULT_WORKSPACE_ID, page, page_size)
    return KnowledgeBaseListResponse(
        items=[_kb_to_response(kb) for kb in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(kb_id: str):
    """获取知识库详情。"""
    kb = await service.get_kb(kb_id, DEFAULT_WORKSPACE_ID)
    if not kb:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _kb_to_response(kb)


@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(kb_id: str, req: UpdateKnowledgeBaseRequest):
    """更新知识库。"""
    kwargs = req.model_dump(exclude_unset=True)
    kb = await service.update_kb(kb_id, DEFAULT_WORKSPACE_ID, **kwargs)
    if not kb:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _kb_to_response(kb)


@router.delete("/{kb_id}")
async def delete_knowledge_base(kb_id: str):
    """删除知识库。"""
    result = await service.delete_kb(kb_id, DEFAULT_WORKSPACE_ID)
    if not result:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return {"ok": True}


# ── Document APIs ──────────────────────────────────────────────────────

@router.post("/{kb_id}/documents/upload", response_model=UploadDocumentResponse)
async def upload_document(kb_id: str, file: UploadFile = File(...)):
    """上传文件到知识库。"""
    # 验证文件格式
    suffix = Path(file.filename or "").suffix.lower()
    supported = {".txt", ".md", ".markdown", ".mdx", ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".htm", ".html", ".csv"}
    if suffix not in supported:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"Unsupported file format. Supported: {', '.join(supported)}")

    # 保存到持久化上传目录（Celery Worker 需要读取文件）
    upload_dir = Path(__file__).parent.parent.parent.parent / "uploads"
    upload_dir.mkdir(exist_ok=True)
    import uuid
    file_id = str(uuid.uuid4())[:8]
    save_path = upload_dir / f"{file_id}_{file.filename or 'unknown'}"

    content = await file.read()
    save_path.write_bytes(content)

    try:
        doc = await service.upload_document(
            kb_id, DEFAULT_WORKSPACE_ID, str(save_path), file.filename or "unknown"
        )
        return UploadDocumentResponse(
            id=doc.id,
            name=doc.name,
            status=doc.status,
            word_count=doc.word_count,
            token_count=doc.token_count,
            created_at=_format_datetime(doc.created_at),
        )
    except Exception:
        # 如果创建文档失败，删除上传的文件
        save_path.unlink(missing_ok=True)
        raise


@router.post("/{kb_id}/documents/manual", response_model=UploadDocumentResponse)
async def create_manual_document(kb_id: str, req: CreateManualDocumentRequest):
    """手动创建文档（纯文本）。"""
    doc = await service.create_manual_document(
        kb_id, DEFAULT_WORKSPACE_ID, req.name, req.content
    )
    return UploadDocumentResponse(
        id=doc.id,
        name=doc.name,
        status=doc.status,
        word_count=doc.word_count,
        token_count=doc.token_count,
        created_at=_format_datetime(doc.created_at),
    )


@router.get("/{kb_id}/documents", response_model=KnowledgeDocumentListResponse)
async def list_documents(
    kb_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出文档。"""
    items, total = await service.list_documents(kb_id, DEFAULT_WORKSPACE_ID, page, page_size)
    return KnowledgeDocumentListResponse(
        items=[_doc_to_response(doc) for doc in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.delete("/{kb_id}/documents/{doc_id}")
async def delete_document(kb_id: str, doc_id: str):
    """删除文档。"""
    result = await service.delete_document(doc_id, DEFAULT_WORKSPACE_ID)
    if not result:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Document not found")
    return {"ok": True}


# ── Segment APIs ───────────────────────────────────────────────────────

@router.get("/documents/{doc_id}/segments", response_model=DocumentSegmentListResponse)
async def list_segments(
    doc_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    """列出文档片段。"""
    items, total = await service.list_segments(doc_id, DEFAULT_WORKSPACE_ID, page, page_size)
    return DocumentSegmentListResponse(
        items=[_segment_to_response(seg) for seg in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put("/segments/{segment_id}")
async def update_segment(segment_id: str, req: UpdateSegmentRequest):
    """更新片段（启用/禁用）。"""
    result = await service.update_segment_enabled(segment_id, DEFAULT_WORKSPACE_ID, req.enabled)
    if not result:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Segment not found")
    return {"ok": True}


# ── Retrieval API ──────────────────────────────────────────────────────

@router.post("/{kb_id}/retrieve", response_model=RetrieveResponse)
async def retrieve(kb_id: str, req: RetrieveRequest):
    """检索知识库。"""
    return await service.retrieve(kb_id, DEFAULT_WORKSPACE_ID, req)
