from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class WorkflowTool(TimestampMixin, Base):
    """Legacy storage for a published Workflow App and its optional surfaces.

    The physical table keeps its original name to preserve existing V1 publications.
    ``tool_enabled``, ``assistant_enabled`` and ``api_enabled`` control independent
    entry surfaces over the same immutable active revision.
    """

    __tablename__ = "workflow_tools"
    __table_args__ = (
        UniqueConstraint("workspace_id", "tool_key", name="uq_workflow_tool_workspace_key"),
        UniqueConstraint("workspace_id", "source_workflow_id", name="uq_workflow_tool_workspace_workflow"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    source_workflow_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("workflows.id", ondelete="RESTRICT"), index=True
    )
    tool_key: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    tool_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assistant_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    api_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assistant_welcome_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    active_revision_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey(
            "workflow_tool_revisions.id",
            name="fk_workflow_tools_active_revision",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        nullable=True,
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    revisions: Mapped[list["WorkflowToolRevision"]] = relationship(
        back_populates="workflow_tool",
        cascade="all, delete-orphan",
        foreign_keys="WorkflowToolRevision.workflow_tool_id",
    )
    active_revision: Mapped["WorkflowToolRevision | None"] = relationship(
        foreign_keys=[active_revision_id], post_update=True
    )


class WorkflowToolRevision(Base):
    """Immutable published contract and workflow snapshot."""

    __tablename__ = "workflow_tool_revisions"
    __table_args__ = (UniqueConstraint("workflow_tool_id", "version", name="uq_workflow_tool_revision_version"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workflow_tool_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("workflow_tools.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_workflow_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    input_schema: Mapped[dict] = mapped_column(JSONB, default=dict)
    output_schema: Mapped[dict] = mapped_column(JSONB, default=dict)
    field_mapping: Mapped[dict] = mapped_column(JSONB, default=dict)
    risk_summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    successful_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    workflow_tool: Mapped[WorkflowTool] = relationship(back_populates="revisions", foreign_keys=[workflow_tool_id])
