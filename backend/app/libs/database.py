"""数据库连接配置。

统一入口已迁移到 app.db.session_factory。
此模块保留 engine 供 Alembic / 测试等场景直接使用。
"""

from app.db.session_factory import get_engine, session_factory  # noqa: F401

# 向后兼容：get_db 供旧代码过渡
from app.db.session_factory import session_factory as _sf  # noqa: F401
