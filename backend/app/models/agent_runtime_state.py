"""Agent Runtime 状态模型 - 用于保存/恢复 agent 执行状态。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AgentRuntimeState(Base):
    """Agent 运行时状态快照。保存 runtime 的消息历史和执行进度，支持中断后恢复。

    与 WorkflowCheckpoint 的区别：
    - WorkflowCheckpoint: 保存工作流画布状态（nodes, edges）
    - AgentRuntimeState: 保存 agent 执行状态（messages, step, tool results）
    """

    __tablename__ = "agent_runtime_states"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(80),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
    )
    workflow_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    
    # 执行状态
    status: Mapped[str] = mapped_column(
        String(20), 
        default="running"  # running, waiting_approval, succeeded, failed, aborted, expired
    )
    current_step: Mapped[int] = mapped_column(default=0)
    
    # 保存的消息历史（JSON 格式）
    messages: Mapped[list] = mapped_column(JSONB, default=list)
    
    # 工具执行结果（可选，用于恢复时跳过已执行的工具）
    tool_results: Mapped[dict] = mapped_column(JSONB, default=dict)
    
    # 错误信息（如果有）
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    
    # 扩展数据
    extra: Mapped[dict] = mapped_column(JSONB, default=dict)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
