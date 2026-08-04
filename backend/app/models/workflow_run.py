from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class WorkflowRun(Base):
    """工作流运行记录。"""

    __tablename__ = "workflow_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True)
    workflow_name: Mapped[str] = mapped_column(String(200), default="")
    workflow_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    target_node_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    invocation_source: Mapped[str] = mapped_column(String(32), default="platform", index=True)
    input: Mapped[str] = mapped_column(Text, default="")
    output: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    steps: Mapped[list] = mapped_column(JSONB, default=list)
    trace_spans: Mapped[list] = mapped_column(JSONB, default=list)
    trace_summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    model: Mapped[str] = mapped_column(String(100), default="")
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    tenant_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    approval_id: Mapped[str | None] = mapped_column(String(96), nullable=True, unique=True)
    approval_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    approval_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approval_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checkpoint: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    step_runs: Mapped[list["WorkflowStepRun"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class WorkflowStepRun(Base):
    """工作流节点级运行记录。"""

    __tablename__ = "workflow_step_runs"

    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True)
    workflow_id: Mapped[str] = mapped_column(String(128), index=True)
    node_id: Mapped[str] = mapped_column(String(128), index=True)
    node_title: Mapped[str] = mapped_column(String(200), default="")
    node_type: Mapped[str] = mapped_column(String(50), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    input: Mapped[str] = mapped_column(Text, default="")
    output: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped[WorkflowRun] = relationship(back_populates="step_runs")
