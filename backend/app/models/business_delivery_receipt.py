"""Private binding to the authoritative business receipt; not a plan review."""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BusinessDeliveryReceipt(Base):
    __tablename__ = "business_delivery_receipts"
    __table_args__ = (
        UniqueConstraint("workspace_id", "run_id", name="uq_bdr_workspace_run"),
        UniqueConstraint("business_tenant_id", "action_id", name="uq_bdr_tenant_action"),
        UniqueConstraint(
            "business_tenant_id", "object_type", "object_id", "business_period",
            name="uq_bdr_tenant_object_period",
        ),
        UniqueConstraint("business_tenant_id", "receipt_id", name="uq_bdr_tenant_receipt"),
        CheckConstraint("plan_revision >= 1", name="ck_bdr_revision"),
        CheckConstraint("NOT manual_review OR receipt_id IS NULL", name="ck_bdr_review_pending"),
        CheckConstraint(
            "(receipt_id IS NULL) = (accepted_at IS NULL)", name="ck_bdr_complete_receipt",
        ),
    )

    workspace_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    action_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    business_tenant_id: Mapped[str] = mapped_column(String(128))
    object_type: Mapped[str] = mapped_column(String(64))
    object_id: Mapped[str] = mapped_column(String(128))
    business_period: Mapped[str] = mapped_column(String(128))
    plan_id: Mapped[str] = mapped_column(String(64))
    plan_revision: Mapped[int] = mapped_column(Integer)
    run_id: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(71))
    manual_review: Mapped[bool] = mapped_column(Boolean, server_default=false())
    receipt_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
