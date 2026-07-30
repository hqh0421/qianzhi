from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, PrimaryKeyConstraint, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Workflow(TimestampMixin, Base):
    """工作流定义。保留 JSON 快照，同时拆分节点和边便于后续 DAG 查询。"""

    __tablename__ = "workflows"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    prompt: Mapped[str] = mapped_column(Text, default="")
    nodes_snapshot: Mapped[list] = mapped_column("nodes", JSONB, default=list)
    edges_snapshot: Mapped[list] = mapped_column("edges", JSONB, default=list)
    settings: Mapped[dict] = mapped_column(JSONB, default=dict)
    tenant_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pinned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    nodes: Mapped[list["WorkflowNode"]] = relationship(
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    edges: Mapped[list["WorkflowEdge"]] = relationship(
        back_populates="workflow",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class WorkflowNode(TimestampMixin, Base):
    """工作流节点。配置字段采用 JSONB，对齐 Sim subBlocks 模式。"""

    __tablename__ = "workflow_nodes"
    __table_args__ = (
        PrimaryKeyConstraint("workflow_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(64))
    workflow_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    node_type: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    position_x: Mapped[float] = mapped_column(Float, default=0)
    position_y: Mapped[float] = mapped_column(Float, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    outputs: Mapped[dict] = mapped_column(JSONB, default=dict)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)

    workflow: Mapped[Workflow] = relationship(back_populates="nodes")


class WorkflowEdge(Base):
    """工作流连线。"""

    __tablename__ = "workflow_edges"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    source_node_id: Mapped[str] = mapped_column(String(64))
    target_node_id: Mapped[str] = mapped_column(String(64))
    source_handle: Mapped[str | None] = mapped_column(String(100), nullable=True)
    target_handle: Mapped[str | None] = mapped_column(String(100), nullable=True)

    workflow: Mapped[Workflow] = relationship(back_populates="edges")
