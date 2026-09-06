from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Conversation(Base):
    """Generic Agent/Copilot conversation session."""

    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_conversations_id_workspace"),
        UniqueConstraint(
            "workspace_id",
            "surface",
            "scope_type",
            "scope_id",
            "key",
            name="uq_conversations_workspace_scope_key",
        ),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    surface: Mapped[str] = mapped_column(String(50), default="workflow_copilot", index=True)
    scope_type: Mapped[str] = mapped_column(String(32), default="workflow", index=True)
    scope_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    workflow_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    key: Mapped[str] = mapped_column(String(100), default="default")
    title: Mapped[str] = mapped_column(String(200), default="新对话")
    summary: Mapped[str] = mapped_column(Text, default="")
    memory: Mapped[dict] = mapped_column(JSONB, default=dict)
    pinned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ConversationMessage(Base):
    """Generic Agent/Copilot conversation message."""

    __tablename__ = "conversation_messages"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    surface: Mapped[str] = mapped_column(String(50), default="workflow_copilot", index=True)
    scope_type: Mapped[str] = mapped_column(String(32), default="workflow", index=True)
    scope_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    workflow_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text, default="")
    tool_calls: Mapped[list] = mapped_column(JSONB, default=list)
    workflow_diff: Mapped[dict] = mapped_column(JSONB, default=dict)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
