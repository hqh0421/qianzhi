from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class WorkspaceAgent(TimestampMixin, Base):
    """Versioned V1 user-agent draft owned by one workspace."""

    __tablename__ = "workspace_agents"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_workspace_agents_workspace_name"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    description: Mapped[str] = mapped_column(String(1000), default="")
    category: Mapped[str] = mapped_column(String(64), default="通用")
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    schema_version: Mapped[str] = mapped_column(String(16), default="1")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    draft_spec: Mapped[dict] = mapped_column(JSONB, default=dict)
    published_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    disabled_reason: Mapped[str] = mapped_column(Text, default="")


class WorkspaceAgentRevision(TimestampMixin, Base):
    __tablename__ = "workspace_agent_revisions"
    __table_args__ = (UniqueConstraint("agent_id", "revision", name="uq_workspace_agent_revision"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("workspace_agents.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    schema_version: Mapped[str] = mapped_column(String(16), default="1")
    snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    published_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class WorkspaceAgentBinding(TimestampMixin, Base):
    __tablename__ = "workspace_agent_bindings"
    __table_args__ = (UniqueConstraint("workspace_id", "agent_id", name="uq_workspace_agent_binding"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("workspace_agents.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
