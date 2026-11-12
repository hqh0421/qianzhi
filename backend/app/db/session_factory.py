"""异步 Session 工厂（对标 Dify core/db/session_factory.py）。

启动时 configure() 一次，之后任何模块通过 session_factory.create_session() 获取新 session。
调用方负责 commit / rollback / close。
"""

import anyio
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("db")

_engine = None
_session_maker: async_sessionmaker[AsyncSession] | None = None
_sync_engine = None
_sync_session_maker: sessionmaker[Session] | None = None


def configure(engine=None):
    """启动时配置 engine 和 sessionmaker，可传入自定义 engine（测试用）。"""
    global _engine, _session_maker
    if engine is None:
        _engine = create_async_engine(
            settings.database_url,
            echo=False,
            pool_size=20,
            max_overflow=10,
            # 禁用 asyncpg prepared statement 缓存，避免 DB schema 变更后报
            # InvalidCachedStatementError
            connect_args={
                "prepared_statement_cache_size": 0,
                "server_settings": {"timezone": settings.app_timezone},
            },
            pool_pre_ping=True,
            pool_recycle=300,
        )
    else:
        _engine = engine
    _session_maker = async_sessionmaker(
        _engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    logger.info("Session factory configured")


def get_engine():
    if _engine is None:
        raise RuntimeError("Engine not configured. Call configure() first.")
    return _engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    if _session_maker is None:
        raise RuntimeError("Session factory not configured. Call configure() first.")
    return _session_maker


def ensure_configured() -> None:
    """幂等初始化：Celery 任务、脚本等没有 lifespan 的入口直接调用。

    API 进程由启动钩子显式 configure()（fail-closed 语义保留），任务类入口
    没有启动钩子——2026-11-12 灰度实测 harness 优化任务在 worker 内撞
    "Session factory not configured"，此助手即为该类入口的统一入口。
    """
    if _engine is None:
        configure()


async def close_session_safely(session: AsyncSession | None) -> None:
    """Finish returning a connection even when an AnyIO request scope is cancelled.

    Starlette cancels requests through an AnyIO ``CancelScope``.  An
    ``asyncio.shield`` only protects against direct task cancellation and does
    not neutralize that enclosing cancel scope, so asyncpg could still be
    interrupted halfway through its graceful close.
    """
    if session is None:
        return
    try:
        with anyio.CancelScope(shield=True):
            await session.close()
    except Exception:
        logger.exception("Session close failed during cleanup")


async def rollback_session_safely(session: AsyncSession | None) -> None:
    """Roll back an interrupted request without inheriting its cancel scope."""
    if session is None:
        return
    try:
        with anyio.CancelScope(shield=True):
            await session.rollback()
    except Exception:
        logger.exception("Session rollback failed during cleanup")


def _configure_sync_session_factory():
    """配置同步 Session 工厂（供缓存查询等场景使用）。"""
    global _sync_engine, _sync_session_maker
    if _sync_engine is None:
        sync_url = settings.database_url.replace("+asyncpg", "").replace("asyncpg", "psycopg2")
        _sync_engine = create_engine(
            sync_url,
            echo=False,
            pool_size=5,
            max_overflow=2,
            pool_pre_ping=True,
            connect_args={"options": f"-c timezone={settings.app_timezone}"},
        )
        _sync_session_maker = sessionmaker(bind=_sync_engine, expire_on_commit=False)


def get_sync_session_maker() -> sessionmaker[Session]:
    """获取同步 Session 工厂（懒加载）。"""
    if _sync_session_maker is None:
        _configure_sync_session_factory()
    if _sync_session_maker is None:
        raise RuntimeError("Sync session factory not configured.")
    return _sync_session_maker


class SessionFactory:
    """全局 Session 工厂单例（对标 Dify 的 SessionFactory）。"""

    @staticmethod
    def configure(engine=None):
        configure(engine)

    @staticmethod
    def ensure_configured():
        ensure_configured()

    @staticmethod
    def get_session_maker() -> async_sessionmaker[AsyncSession]:
        return get_session_maker()

    @staticmethod
    def create_session() -> AsyncSession:
        return get_session_maker()()

    @staticmethod
    def create_sync_session() -> Session:
        """创建同步 Session（供缓存查询等场景使用）。"""
        return get_sync_session_maker()()


# 全局单例，应用启动后可直接使用
session_factory = SessionFactory()
