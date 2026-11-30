"""Agent 文件工具的归属写入辅助（10/05 · FR-1：写入必留归属）。

AI 以用户身份产出的文件归属该用户（05 §9.3 术语表）；默认 ``personal``——
需要团队共享时由用户在文件库显式调整（05/FR-3 默认值口径）。
无请求上下文（后台工作流触发）时 created_by 为 None、scope 仍显式 personal，
Owner/Admin 可按 §9.3 离职治理接管。
"""

from __future__ import annotations

from typing import Any

SCOPE_PERSONAL = "personal"


def actor_file_ownership() -> dict[str, Any]:
    """返回 WorkspaceFile 创建时应写入的归属字段（created_by + resource_scope）。"""
    from app.api.v1.identity import current_actor_context

    actor = current_actor_context()
    return {
        "created_by": actor.user_id if actor else None,
        "resource_scope": SCOPE_PERSONAL,
    }
