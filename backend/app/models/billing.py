"""工作区 SaaS 套餐与支付宝网页收款 ORM 模型。"""

from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class BillingOrder(Base, UUIDMixin, TimestampMixin):
    """SaaS 套餐支付订单。"""

    __tablename__ = "billing_orders"

    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    out_trade_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    trade_no: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    plan_code: Mapped[str] = mapped_column(String(64), nullable=False)
    subject: Mapped[str] = mapped_column(String(256), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    refunded_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        server_default=text("0.00"),
    )
    currency: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'CNY'"))
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'PENDING_PAYMENT'"),
    )
    alipay_trade_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    app_id: Mapped[str] = mapped_column(String(64), nullable=False)
    buyer_logon_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    entitlement_granted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BillingNotifyEvent(Base, UUIDMixin, TimestampMixin):
    """支付宝异步通知持久化幂等台账。"""

    __tablename__ = "billing_notify_events"

    notify_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    out_trade_no: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    trade_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notify_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    trade_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    event_kind: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'OTHER'"))
    payload: Mapped[dict] = mapped_column(
        postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
        nullable=False,
    )


class BillingRefund(Base, UUIDMixin, TimestampMixin):
    """工作区订单退款记录（支持同一 out_request_no 幂等重试）。"""

    __tablename__ = "billing_refunds"

    order_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("billing_orders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    out_trade_no: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    out_request_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    refund_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'PENDING'"))
    fund_change: Mapped[str | None] = mapped_column(String(8), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkspacePlanEntitlement(Base, UUIDMixin, TimestampMixin):
    """工作区当前 SaaS 套餐与算力点数权益。"""

    __tablename__ = "workspace_plan_entitlements"

    workspace_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    plan_code: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("'free'"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'ACTIVE'"))
    credits_balance: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_order_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
