"""千智 FastAPI 应用入口。"""

import asyncio
import json
import logging
import os
import sys
import time
from contextlib import asynccontextmanager

# Windows 本地源码运行：ProactorEventLoop 与 psycopg async 不兼容
# （psycopg.InterfaceError: cannot use the 'ProactorEventLoop'）——进程级
# 切 Selector 策略（v3.0.1 冒烟实锤；生产 Linux 分支不进，零影响）。
if sys.platform == "win32" and not isinstance(
    asyncio.get_event_loop_policy(), asyncio.WindowsSelectorEventLoopPolicy
):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (
    agent,
    agent_access_token,
    agent_plans,
    agent_registry,
    agent_session,
    agent_trigger,
    billing,
    conversation,
    creator,
    data_table,
    directory,
    file,
    harness_rsi,
    identity,
    integrations,
    knowledge,
    model,
    model_gateway,
    workflow,
    workflow_app,
    workflow_checkpoint,
    workflow_external,
    workflow_external_admin,
    workflow_generate_stream,
    workflow_schedule,
    workflow_stream,
)
from app.config import settings
from app.libs.logging import configure_stdio_utf8, get_logger, setup_logging
from app.services.agent_event_store import agent_event_retention_loop
from app.services.agent_native_runtime_resources import agent_native_runtime_resources
from app.services.agent_trigger_execution_service import (
    agent_trigger_executor_loop,
    agent_trigger_scheduler_loop,
    pinned_plan_scheduler_loop,
)
from app.services.harness_reaper_service import harness_reaper_loop
from app.services.model_marketplace_sync_service import catalog_sync_loop
from app.services.object_storage_service import ObjectStorageService
from app.services.outbox_reconcile_service import run_outbox_reconcile_loop
from app.services.workflow_schedule_service import scheduler_loop

logger = get_logger("main")


async def start_agent_runtime_resources() -> bool:
    """Start Native runtime resources and propagate readiness failures."""
    await agent_native_runtime_resources.start()
    logger.info("Workspace Agent runtime: persistence initialized")
    return True


async def stop_agent_runtime_resources(started: bool) -> None:
    """Release Native resources only when this process acquired them."""
    if started:
        await agent_native_runtime_resources.stop()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化资源，关闭时清理。"""
    configure_stdio_utf8()
    setup_logging(level="DEBUG" if settings.debug else "INFO")
    logger.info("=== Qianzhi API starting === env=%s debug=%s", settings.app_env, settings.debug)
    logger.info(
        "Database: %s", settings.database_url.split("@")[-1] if "@" in settings.database_url else settings.database_url
    )
    logger.info("Redis: %s", settings.redis_url)

    # scripts/dev.ps1 owns migrations by default. The application-side fallback
    # is opt-in so uvicorn reload children cannot run concurrent upgrades.
    from app.db.migrations import upgrade_database_for_development

    development_database_upgraded = upgrade_database_for_development(settings.app_env)
    if development_database_upgraded:
        # Alembic's env.py configures its own logging. Restore application
        # handlers before continuing startup.
        setup_logging(level="DEBUG" if settings.debug else "INFO")

    # 初始化 Session Factory（对标 Dify：启动时 configure 一次）
    from app.db.session_factory import session_factory

    session_factory.configure()
    logger.info("Session factory initialized")

    logger.info(
        "Database schema managed by Alembic; development auto-migration=%s",
        development_database_upgraded,
    )

    storage_service = ObjectStorageService()
    minio_ready = False
    for attempt in range(1, 4):
        try:
            await storage_service.ensure_bucket()
            logger.info("MinIO bucket ensured: %s", settings.minio_bucket)
            minio_ready = True
            break
        except Exception as e:
            logger.warning("MinIO connect attempt %d/3 failed: %s", attempt, str(e)[:120])
            if attempt < 3:
                await asyncio.sleep(2)
            else:
                logger.error("MinIO not available after 3 attempts, file upload will fail")

    if minio_ready:
        try:
            from app.services.workspace_skill_service import WorkspaceSkillService

            async with session_factory.create_session() as session:
                migrated = await WorkspaceSkillService(session).backfill_missing_packages()
                await session.commit()
            if migrated:
                logger.info("Migrated legacy Skill packages to MinIO: count=%d", migrated)
        except Exception:
            logger.exception("Legacy Skill package migration to MinIO failed")

    # V1 single-instance scheduler. Distributed coordination remains a V2 concern.
    schedule_task = asyncio.create_task(scheduler_loop())
    # 17/FR-2a：常驻任务定时源到期扫描（cron claim+投递同事务，03 持久队列）。
    agent_trigger_scheduler_task = asyncio.create_task(agent_trigger_scheduler_loop())
    # 03 持久队列执行器（v3.0）：queued 认领（SKIP LOCKED 互斥）+ 失联收割，
    # 多实例各自运行本循环，重启后 queued 积压由任意实例继续认领。
    # 被钉住的计划调度（v3.0）：pinned + schedule → 定时确定性复跑（03 队列）。
    pinned_plan_scheduler_task = asyncio.create_task(pinned_plan_scheduler_loop())
    agent_trigger_executor_task = asyncio.create_task(agent_trigger_executor_loop())
    event_retention_task = asyncio.create_task(agent_event_retention_loop())
    harness_reaper_task = asyncio.create_task(harness_reaper_loop())
    # 18/FR-7：提交窗口 outbox 收敛器（自动对账闭环）。
    outbox_reconcile_task = asyncio.create_task(run_outbox_reconcile_loop())
    # 模型市场目录定时同步（models.dev -> model_marketplace_*，默认每日一次）。
    catalog_sync_task = asyncio.create_task(catalog_sync_loop())
    native_runtime_started = False
    try:
        # Native is fail-closed: a missing or stale agent runtime schema aborts API
        # startup. Explicit Legacy rollback does not depend on Native storage.
        native_runtime_started = await start_agent_runtime_resources()
        yield
    finally:
        schedule_task.cancel()
        agent_trigger_scheduler_task.cancel()
        agent_trigger_executor_task.cancel()
        pinned_plan_scheduler_task.cancel()
        event_retention_task.cancel()
        harness_reaper_task.cancel()
        await asyncio.gather(
            schedule_task, event_retention_task, harness_reaper_task, outbox_reconcile_task,
            catalog_sync_task, agent_trigger_scheduler_task, agent_trigger_executor_task,
            pinned_plan_scheduler_task,
            return_exceptions=True,
        )
        await stop_agent_runtime_resources(native_runtime_started)

    # TODO: 关闭 Redis 连接
    logger.info("=== Qianzhi API stopped ===")


# 安全收敛(2026-08-27 审计): API 目录与 Swagger 仅开发环境暴露,
# 生产/预发一律关闭, 避免匿名枚举全部端点与参数结构。
_docs_enabled = settings.app_env.lower() in {"development", "dev"}

app = FastAPI(
    title=settings.app_name,
    description="Qianzhi Agent Platform API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    """记录 422 请求体验证错误，便于排查前后端字段不一致。"""
    try:
        raw_body = await request.body()
        decoded_body = raw_body.decode("utf-8", errors="replace")
    except Exception:
        decoded_body = "<failed-to-read-body>"

    # default=str: 校验错误 ctx 里可能携带异常对象(如自定义 validator 抛出),
    # 兜底序列化, 避免 422 处理器自身崩溃变成 500(2026-08-27 审计回归发现)。
    logger.warning(
        "Request validation failed: method=%s path=%s errors=%s body=%s",
        request.method,
        request.url.path,
        json.dumps(exc.errors(), ensure_ascii=False, default=str),
        decoded_body[:4000],
    )
    # 先经 JSON 往返序列化净化(异常对象 -> 字符串), 防止响应渲染再次抛错。
    sanitized_errors = json.loads(json.dumps(exc.errors(), ensure_ascii=False, default=str))
    return JSONResponse(
        status_code=422,
        content={"detail": sanitized_errors},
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
    allow_origins=["http://localhost:3000", "http://localhost:3001", "http://localhost:4000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 07/FR-V2-4：千智作为 remote MCP Server（开放接入面能力侧）。
# 鉴权即个人接入凭据（ASGI 包装层实时校验，撤销即 401）；SDK 缺席时降级登记不崩。
try:
    from app.services.agent_mcp_server import build_mcp_server

    app.mount("/api/v1/mcp", build_mcp_server())
    logger.info("Remote MCP Server mounted at /api/v1/mcp")
except ImportError as _mcp_err:
    logger.warning("MCP SDK 未安装，开放接入面（remote MCP Server）未启用: %s", _mcp_err)

# 注册 API 路由
app.include_router(model.router, prefix="/api/v1/model", tags=["Model Config"])
app.include_router(billing.router, prefix="/api/v1/billing", tags=["Billing"])
app.include_router(billing.public_router, prefix="/api/v1/billing", tags=["Billing"])
app.include_router(identity.router, prefix="/api/v1/auth", tags=["Identity"])
app.include_router(agent.router, prefix="/api/v1/agents", tags=["Agents"])
app.include_router(agent_registry.router, prefix="/api/v1/agents/registry", tags=["Agent Registry"])
app.include_router(harness_rsi.router, prefix="/api/v1/agents/registry", tags=["Harness RSI"])
app.include_router(integrations.router, prefix="/api/v1/integrations", tags=["Integrations"])
app.include_router(integrations.oauth_callback_router, prefix="/api/v1/integrations", tags=["Integrations"])
app.include_router(agent_session.router, prefix="/api/v1/agents/sessions", tags=["Agent Sessions"])
app.include_router(agent_trigger.router, prefix="/api/v1/agent-triggers", tags=["Agent Triggers"])
app.include_router(agent_plans.router, prefix="/api/v1/agent-plans", tags=["Agent Plans"])
app.include_router(creator.router)
app.include_router(agent_access_token.router, prefix="/api/v1/agent-access-tokens", tags=["Agent Access Tokens"])
app.include_router(model_gateway.router, prefix="/api/v1/model-gateway", tags=["Model Gateway"])
app.include_router(directory.router, prefix="/api/v1/directory", tags=["Directory"])
app.include_router(agent_trigger.webhook_router, prefix="/api/v1/agent-triggers", tags=["Agent Triggers"])
app.include_router(conversation.router, prefix="/api/v1/conversations", tags=["Conversations"])
# Register this literal path before workflow.router's /{workflow_id} route.
app.include_router(workflow_checkpoint.router, prefix="/api/v1", tags=["Workflow Checkpoints"])
app.include_router(workflow_schedule.router, prefix="/api/v1/workflows", tags=["Workflow Schedules"])
app.include_router(workflow.router, prefix="/api/v1/workflows", tags=["Workflows"])
app.include_router(workflow_app.router, prefix="/api/v1/workflow-apps", tags=["Workflow Apps"])
app.include_router(workflow_external.router, prefix="/api/v1/external", tags=["Workflow External API"])
app.include_router(workflow_external_admin.router, prefix="/api/v1/workflows", tags=["Workflow External API Admin"])
app.include_router(workflow_stream.router, prefix="/api/v1/workflows", tags=["Workflow Stream"])
app.include_router(workflow_generate_stream.router, prefix="/api/v1/workflows", tags=["Workflow Generate Stream"])
app.include_router(knowledge.router, prefix="/api/v1/knowledge-bases", tags=["Knowledge"])
app.include_router(file.router, prefix="/api/v1/files", tags=["Files"])
app.include_router(data_table.router, prefix="/api/v1/tables", tags=["Data Tables"])


@app.get("/health")
async def health_check():
    # version 由镜像构建时注入（scripts/build.ps1 -Version），线上可直接核对发布版本，
    # 避免"分支名=版本号=镜像 tag"导致无法回答当前跑的是哪一版。
    return {"status": "ok", "service": "qianzhi-api", "version": os.getenv("APP_VERSION", "dev")}
