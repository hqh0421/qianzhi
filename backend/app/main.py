"""千智 FastAPI 应用入口。"""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.libs.logging import configure_stdio_utf8, get_logger, setup_logging
from app.api.v1 import agent, agent_registry, agent_session, conversation, file, identity, knowledge, model, workflow, workflow_checkpoint, workflow_generate_stream, workflow_stream
from app.services.object_storage_service import ObjectStorageService

logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化资源，关闭时清理。"""
    configure_stdio_utf8()
    setup_logging(level="DEBUG" if settings.debug else "INFO")
    logger.info("=== Qianzhi API starting === env=%s debug=%s", settings.app_env, settings.debug)
    logger.info("Database: %s", settings.database_url.split("@")[-1] if "@" in settings.database_url else settings.database_url)
    logger.info("Redis: %s", settings.redis_url)

    # 初始化 Session Factory（对标 Dify：启动时 configure 一次）
    from app.db.session_factory import session_factory
    session_factory.configure()
    logger.info("Session factory initialized")

    # 开发阶段自动确保 ORM 表存在；正式迁移后改为 Alembic 管理。
    from app.db.session_factory import get_engine
    from app.models import (
        ModelConfig, Workflow, WorkflowEdge, WorkflowNode,
        WorkflowCheckpoint, AgentRuntimeState, WorkspaceSkill, WorkspaceMcpServer, WorkspaceMcpTool, User, Workspace, WorkspaceMember, AuthSession, PasswordResetToken, WorkspaceInvitation,
    )  # noqa: F401
    from app.models.knowledge import KnowledgeBase, KnowledgeDocument, DocumentSegment, KnowledgeProcessRule, KnowledgeQuery  # noqa: F401
    from app.models.base import Base

    async with get_engine().begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS model_type VARCHAR(50) NOT NULL DEFAULT 'llm'"))
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS name VARCHAR(200) NOT NULL DEFAULT ''"))
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS is_full_url BOOLEAN NOT NULL DEFAULT false"))
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS is_default BOOLEAN NOT NULL DEFAULT false"))
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT true"))
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS context_window INTEGER NOT NULL DEFAULT 128000"))
        await conn.execute(text("ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS thinking_mode BOOLEAN NOT NULL DEFAULT false"))
        await conn.execute(text("ALTER TABLE workflow_nodes ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT true"))
        await conn.execute(text("ALTER TABLE workflow_nodes ADD COLUMN IF NOT EXISTS outputs JSONB NOT NULL DEFAULT '{}'::jsonb"))
        await conn.execute(text("ALTER TABLE workflow_nodes ADD COLUMN IF NOT EXISTS data JSONB NOT NULL DEFAULT '{}'::jsonb"))
        await conn.execute(text("ALTER TABLE workflow_edges ADD COLUMN IF NOT EXISTS source_handle VARCHAR(100)"))
        await conn.execute(text("ALTER TABLE workflow_edges ADD COLUMN IF NOT EXISTS target_handle VARCHAR(100)"))
        await conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS path VARCHAR(1000) NOT NULL DEFAULT ''"))
        # 兼容已存在的 document_segments 表；create_all 不会为旧表新增列。
        await conn.execute(text("ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS content_type VARCHAR(32) NOT NULL DEFAULT 'text'"))
        await conn.execute(text("ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS block_type VARCHAR(16) NOT NULL DEFAULT 'chunk'"))
        await conn.execute(text("ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS parent_id VARCHAR(64) NOT NULL DEFAULT ''"))
        await conn.execute(text("ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS start_position INTEGER NOT NULL DEFAULT 0"))
        await conn.execute(text("ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS retrieval_config JSONB DEFAULT '{}'::jsonb"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_segments_parent ON document_segments(document_id, parent_id)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_model_configs_type_default ON model_configs(model_type, is_default, enabled)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_model_configs_provider_model ON model_configs(provider_id, model, model_type)"))
    logger.info("Database tables ensured")

    storage_service = ObjectStorageService()
    for attempt in range(1, 4):
        try:
            await storage_service.ensure_bucket()
            logger.info("MinIO bucket ensured: %s", settings.minio_bucket)
            break
        except Exception as e:
            logger.warning("MinIO connect attempt %d/3 failed: %s", attempt, str(e)[:120])
            if attempt < 3:
                import asyncio
                await asyncio.sleep(2)
            else:
                logger.error("MinIO not available after 3 attempts, file upload will fail")

    # TODO: 初始化 Redis 连接
    yield

    # TODO: 关闭 Redis 连接
    logger.info("=== Qianzhi API stopped ===")


app = FastAPI(
    title=settings.app_name,
    description="Qianzhi Agent Platform API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    """记录 422 请求体验证错误，便于排查前后端字段不一致。"""
    try:
        raw_body = await request.body()
        decoded_body = raw_body.decode("utf-8", errors="replace")
    except Exception:
        decoded_body = "<failed-to-read-body>"

    logger.warning(
        "Request validation failed: method=%s path=%s errors=%s body=%s",
        request.method,
        request.url.path,
        json.dumps(exc.errors(), ensure_ascii=False),
        decoded_body[:4000],
    )
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
    )


# ------------------------------------------
# 请求/响应日志中间件
# ------------------------------------------
@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    """记录每个请求的方法、路径、状态码、耗时。"""
    start = time.time()
    method = request.method
    path = request.url.path
    client = request.client.host if request.client else "unknown"

    logger.info(">> %s %s from %s", method, path, client)

    try:
        response = await call_next(request)
    except asyncio.CancelledError:
        duration_ms = (time.time() - start) * 1000
        logger.warning("<< %s %s cancelled %.1fms", method, path, duration_ms)
        raise
    except Exception as e:
        duration_ms = (time.time() - start) * 1000
        logger.error("<< %s %s FAILED %.1fms error=%s", method, path, duration_ms, str(e))
        raise

    duration_ms = (time.time() - start) * 1000
    level = logging.WARNING if response.status_code >= 400 else logging.INFO
    logger.log(level, "<< %s %s -> %d %.1fms", method, path, response.status_code, duration_ms)

    return response


# CORS 配置：允许前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由
app.include_router(model.router, prefix="/api/v1/model", tags=["Model Config"])
app.include_router(identity.router, prefix="/api/v1/auth", tags=["Identity"])
app.include_router(agent.router, prefix="/api/v1/agents", tags=["Agents"])
app.include_router(agent_registry.router, prefix="/api/v1/agents/registry", tags=["Agent Registry"])
app.include_router(agent_session.router, prefix="/api/v1/agents/sessions", tags=["Agent Sessions"])
app.include_router(conversation.router, prefix="/api/v1/conversations", tags=["Conversations"])
app.include_router(workflow.router, prefix="/api/v1/workflows", tags=["Workflows"])
app.include_router(workflow_checkpoint.router, prefix="/api/v1", tags=["Workflow Checkpoints"])
app.include_router(workflow_stream.router, prefix="/api/v1/workflows", tags=["Workflow Stream"])
app.include_router(workflow_generate_stream.router, prefix="/api/v1/workflows", tags=["Workflow Generate Stream"])
app.include_router(knowledge.router, prefix="/api/v1/knowledge-bases", tags=["Knowledge"])
app.include_router(file.router, prefix="/api/v1/files", tags=["Files"])


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "qianzhi-api"}
