"""Alembic 迁移环境配置。"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config import settings
from app.models.base import Base

# 导入所有模型，确保 Alembic 能检测到
from app.models.knowledge import KnowledgeBase, KnowledgeDocument, DocumentSegment  # noqa: F401
from app.models.model_config import ModelConfig  # noqa: F401
from app.models.workflow import Workflow, WorkflowEdge, WorkflowNode  # noqa: F401
from app.models.workflow_run import WorkflowRun, WorkflowStepRun  # noqa: F401

config = context.config
# Alembic 需要同步 PostgreSQL URL，将异步 URL 转换为同步
sync_url = settings.database_url.replace("+asyncpg", "").replace("asyncpg", "psycopg2")
config.set_main_option("sqlalchemy.url", sync_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """离线模式迁移。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """在线模式迁移。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
