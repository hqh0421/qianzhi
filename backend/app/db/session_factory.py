"""异步 Session 工厂（对标 Dify core/db/session_factory.py）。

启动时 configure() 一次，之后任何模块通过 session_factory.create_session() 获取新 session。
调用方负责 commit / rollback / close。
"""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("db")

_engine = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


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
            connect_args={"prepared_statement_cache_size": 0},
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


async def close_session_safely(session: AsyncSession | None) -> None:
    """Shield session close from request cancellation to reduce noisy asyncpg errors."""
    if session is None:
        return
    try:
        await asyncio.shield(session.close())
    except asyncio.CancelledError:
        logger.warning("Session close was cancelled while cleaning up a request")
        raise
    except Exception:
        logger.exception("Session close failed during cleanup")


class SessionFactory:
    """全局 Session 工厂单例（对标 Dify 的 SessionFactory）。"""

    @staticmethod
    def configure(engine=None):
        configure(engine)

    @staticmethod
    def get_session_maker() -> async_sessionmaker[AsyncSession]:
        return get_session_maker()

    @staticmethod
    def create_session() -> AsyncSession:
        return get_session_maker()()


# 全局单例，应用启动后可直接使用
session_factory = SessionFactory()
