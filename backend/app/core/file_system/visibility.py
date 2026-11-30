"""资源可见集合解析（10/FR-V2-2 · 05 §9 · 04 §9 · 12 §4.2b）。

口径（模块 12 §4.2b）：
- 可见集合 = ``team`` 全部 + 自己创建的 ``personal``
- Owner/Admin 另可读成员的 ``personal``（读取须留 resource.admin_access 审计，
  由调用方依据本模块返回的 admin_viewed 标记落审计）
- 越权一律按"不存在"处理（统一 404，不泄露存在性），由调用方落 access.denied 审计
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_

ROLE_ADMIN_LEVEL = {"owner", "admin"}
SCOPE_TEAM = "team"
SCOPE_PERSONAL = "personal"


def is_admin_level(role: str | None) -> bool:
    return str(role or "").lower() in ROLE_ADMIN_LEVEL


def visible_condition(model: Any, *, user_id: str, admin_level: bool):
    """构造 SQLAlchemy 可见集合过滤条件。

    - 非管理员：team 全部 + created_by == 自己的 personal
    - 管理员：team + 全部 personal（读取时由调用方写 admin_access 审计）
    """
    scope = model.resource_scope
    creator = model.created_by
    team_visible = scope == SCOPE_TEAM
    own_personal = and_(scope == SCOPE_PERSONAL, creator == user_id)
    if admin_level:
        return or_(team_visible, own_personal, scope == SCOPE_PERSONAL)
    return or_(team_visible, own_personal)


def is_visible(record: Any, *, user_id: str, admin_level: bool) -> bool:
    """内存版可见性判定（单对象路径使用）。"""
    scope = getattr(record, "resource_scope", SCOPE_TEAM)
    creator = getattr(record, "created_by", None)
    if scope == SCOPE_TEAM:
        return True
    if scope == SCOPE_PERSONAL:
        return bool(admin_level or creator == user_id)
    return False


def admin_viewed(record: Any, *, user_id: str) -> bool:
    """该读取是否属于管理员查看他人 personal 资源（调用方据此落审计）。"""
    return (
        getattr(record, "resource_scope", "") == SCOPE_PERSONAL
        and getattr(record, "created_by", None) != user_id
    )
