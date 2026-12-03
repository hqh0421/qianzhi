"""开放接入面（模块 07 §11 · 07/FR-V2-4）：个人接入凭据。

员工本地客户端（remote MCP client）以个人凭据接入工作区能力面——
凭据按用户签发、只存哈希（明文仅签发/创建响应出现一次）、可随时撤销
且撤销后既有连接立即失效（撤销即查哈希表不存在）。动作全量审计、计入配额。
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class AgentAccessToken(TimestampMixin, Base):
    """个人接入凭据（07/FR-V2-4）：能力面（remote MCP Server）的调用身份。"""

    __tablename__ = "agent_access_tokens"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120), default="接入凭据")
    # sha256(token)——明文令牌不落库（仅签发响应返回一次，安全口径同 webhook_secret）
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    token_prefix: Mapped[str] = mapped_column(String(16), default="")  # 前 8 位供面板辨识
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False, index=True)  # active/revoked
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
