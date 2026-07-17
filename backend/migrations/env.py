"""Alembic 迁移环境配置。"""

from logging.config import fileConfig

from alembic import context
from alembic.operations import ops
from sqlalchemy import engine_from_config, pool

# 导入统一模型入口，确保 Alembic 能检测到全部 ORM 表。
import app.models  # noqa: F401
from app.config import settings
from app.models.base import Base

config = context.config
# Alembic 需要同步 PostgreSQL URL，将异步 URL 转换为同步
sync_url = settings.database_url.replace("+asyncpg", "").replace("asyncpg", "psycopg2")
config.set_main_option("sqlalchemy.url", sync_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
UNMANAGED_TABLES = {"agents", "agent_runs", "rag_vectors", "rag_keywords"}


def include_name(name, type_, parent_names):
    """Skip unmanaged tables before reflection, including pgvector columns."""
    return not (type_ == "table" and name in UNMANAGED_TABLES)


def include_object(object_, name, type_, reflected, compare_to):
    """Keep runtime-managed and retired legacy tables outside ORM autogenerate."""
    if type_ == "table" and name in UNMANAGED_TABLES:
        return False
    if type_ == "index" and object_.table.name in UNMANAGED_TABLES:
        return False
    # Existing development databases contain extra legacy indexes/columns from
    # init.sql. Preserve them; only ORM additions and explicit future removals
    # should be generated automatically.
    if reflected and compare_to is None and type_ in {"column", "index"}:
        return False
    return True


def _remove_table_comment_operations(container) -> None:
    """Ignore comments left by the retired init.sql schema bootstrap."""
    filtered = []
    for operation in container.ops:
        if isinstance(operation, (ops.CreateTableCommentOp, ops.DropTableCommentOp)):
            continue
        if hasattr(operation, "ops"):
            _remove_table_comment_operations(operation)
        filtered.append(operation)
    container.ops = filtered


def process_revision_directives(context_, revision, directives) -> None:
    if not directives:
        return
    script = directives[0]
    _remove_table_comment_operations(script.upgrade_ops)
    _remove_table_comment_operations(script.downgrade_ops)


def run_migrations_offline() -> None:
    """离线模式迁移。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        include_name=include_name,
        include_object=include_object,
        process_revision_directives=process_revision_directives,
    )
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
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_name=include_name,
            include_object=include_object,
            process_revision_directives=process_revision_directives,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
