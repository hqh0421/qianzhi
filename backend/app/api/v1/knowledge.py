"""Knowledge base API routes."""

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.libs.logging import get_logger
from app.schemas.knowledge import (
    CreateKnowledgeBaseRequest,
    CreateManualDocumentRequest,
    DocumentSegmentListResponse,
    DocumentSegmentResponse,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
    RetrieveRequest,
    RetrieveResponse,
    UpdateKnowledgeBaseRequest,
    UpdateSegmentRequest,
    UploadDocumentResponse,
)
from app.services.knowledge_service import KnowledgeService
from app.services.object_storage_service import ObjectStorageService, build_knowledge_upload_object_name

logger = get_logger("api.knowledge")
router = APIRouter()

DEFAULT_WORKSPACE_ID = "default"

service = KnowledgeService()
storage_service = ObjectStorageService()


def _format_datetime(dt) -> str:
    return dt.isoformat() if dt else ""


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
        path=doc.path or "",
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


@router.post("", response_model=KnowledgeBaseResponse)
async def create_knowledge_base(req: CreateKnowledgeBaseRequest):
    kb = await service.create_kb(DEFAULT_WORKSPACE_ID, req)
    return _kb_to_response(kb)


@router.get("", response_model=KnowledgeBaseListResponse)
async def list_knowledge_bases(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    items, total = await service.list_kbs(DEFAULT_WORKSPACE_ID, page, page_size)
    return KnowledgeBaseListResponse(
        items=[_kb_to_response(kb) for kb in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(kb_id: str):
    kb = await service.get_kb(kb_id, DEFAULT_WORKSPACE_ID)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _kb_to_response(kb)


@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(kb_id: str, req: UpdateKnowledgeBaseRequest):
    kb = await service.update_kb(kb_id, DEFAULT_WORKSPACE_ID, **req.model_dump(exclude_unset=True))
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _kb_to_response(kb)


@router.delete("/{kb_id}")
async def delete_knowledge_base(kb_id: str):
    result = await service.delete_kb(kb_id, DEFAULT_WORKSPACE_ID)
    if not result:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return {"ok": True}


@router.post("/{kb_id}/documents/upload", response_model=UploadDocumentResponse)
async def upload_document(kb_id: str, file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    supported = {".txt", ".md", ".markdown", ".mdx", ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".htm", ".html", ".csv"}
    if suffix not in supported:
        raise HTTPException(status_code=400, detail=f"Unsupported file format. Supported: {', '.join(supported)}")

    import uuid

    file_id = str(uuid.uuid4())[:8]
    file_name = file.filename or "unknown"
    object_name = build_knowledge_upload_object_name(kb_id, file_id, file_name)
    file_bytes = await file.read()

    try:
        await storage_service.upload_bytes(object_name, file_bytes, file.content_type)
        doc = await service.upload_document(
            kb_id,
            DEFAULT_WORKSPACE_ID,
            file_name=file_name,
            file_id=file_id,
            object_name=object_name,
        )
        return UploadDocumentResponse(
            id=doc.id,
            name=doc.name,
            path=doc.path or "",
            status=doc.status,
            word_count=doc.word_count,
            token_count=doc.token_count,
            created_at=_format_datetime(doc.created_at),
        )
    except Exception:
        await storage_service.delete_object(object_name)
        raise


@router.post("/{kb_id}/documents/manual", response_model=UploadDocumentResponse)
async def create_manual_document(kb_id: str, req: CreateManualDocumentRequest):
    doc = await service.create_manual_document(kb_id, DEFAULT_WORKSPACE_ID, req.name, req.content)
    return UploadDocumentResponse(
        id=doc.id,
        name=doc.name,
        path=doc.path or "",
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
    items, total = await service.list_documents(kb_id, DEFAULT_WORKSPACE_ID, page, page_size)
    return KnowledgeDocumentListResponse(
        items=[_doc_to_response(doc) for doc in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.delete("/{kb_id}/documents/{doc_id}")
async def delete_document(kb_id: str, doc_id: str):
    result = await service.delete_document(doc_id, DEFAULT_WORKSPACE_ID)
    if not result:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"ok": True}


@router.get("/documents/{doc_id}/segments", response_model=DocumentSegmentListResponse)
async def list_segments(
    doc_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    items, total = await service.list_segments(doc_id, DEFAULT_WORKSPACE_ID, page, page_size)
    return DocumentSegmentListResponse(
        items=[_segment_to_response(seg) for seg in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put("/segments/{segment_id}")
async def update_segment(segment_id: str, req: UpdateSegmentRequest):
    result = await service.update_segment_enabled(segment_id, DEFAULT_WORKSPACE_ID, req.enabled)
    if not result:
        raise HTTPException(status_code=404, detail="Segment not found")
    return {"ok": True}


@router.post("/{kb_id}/retrieve", response_model=RetrieveResponse)
async def retrieve(kb_id: str, req: RetrieveRequest):
    return await service.retrieve(kb_id, DEFAULT_WORKSPACE_ID, req)
