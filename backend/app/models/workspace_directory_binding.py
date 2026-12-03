"""企业组织目录绑定（模块 01 §9 · 01/FR-V2-3，v2.9.5）。

目录事实源在 Casdoor（Organizations + 组织树 groups）——千智不复制部门树
（防双写不一致）；本表只登记"工作区 ↔ Casdoor 组织"的业务绑定，供
01/FR-V2-2 的 Agent 部门/汇报线映射确定目录作用域。
"""

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class WorkspaceDirectoryBinding(TimestampMixin, Base):
    """工作区 ↔ Casdoor 组织绑定（一个工作区绑定一个组织目录）。"""

    __tablename__ = "workspace_directory_bindings"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_workspace_directory_binding"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("workspaces.id", ondelete="CASCADE"), unique=True, index=True
    )
    casdoor_org_name: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
