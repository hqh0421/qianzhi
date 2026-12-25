"""Add billing_orders, billing_notify_events, billing_refunds, and workspace_plan_entitlements tables.

Revision ID: 20261218_0081
Revises: 20261218_0080
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261218_0081"
down_revision = "20261218_0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "billing_orders",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("out_trade_no", sa.String(length=64), nullable=False),
        sa.Column("trade_no", sa.String(length=64), nullable=True),
        sa.Column("plan_code", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=256), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "refunded_amount",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'CNY'")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'PENDING_PAYMENT'")),
        sa.Column("alipay_trade_status", sa.String(length=32), nullable=True),
        sa.Column("app_id", sa.String(length=64), nullable=False),
        sa.Column("buyer_logon_id", sa.String(length=128), nullable=True),
        sa.Column(
            "entitlement_granted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_billing_orders_workspace_id", "billing_orders", ["workspace_id"])
    op.create_index("ix_billing_orders_out_trade_no", "billing_orders", ["out_trade_no"], unique=True)
    op.create_index("ix_billing_orders_trade_no", "billing_orders", ["trade_no"])

    op.create_table(
        "billing_notify_events",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("notify_id", sa.String(length=128), nullable=False),
        sa.Column("out_trade_no", sa.String(length=64), nullable=False),
        sa.Column("trade_no", sa.String(length=64), nullable=True),
        sa.Column("notify_type", sa.String(length=64), nullable=True),
        sa.Column("trade_status", sa.String(length=32), nullable=True),
        sa.Column("event_kind", sa.String(length=32), nullable=False, server_default=sa.text("'OTHER'")),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_billing_notify_events_notify_id", "billing_notify_events", ["notify_id"], unique=True)
    op.create_index("ix_billing_notify_events_out_trade_no", "billing_notify_events", ["out_trade_no"])

    op.create_table(
        "billing_refunds",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("out_trade_no", sa.String(length=64), nullable=False),
        sa.Column("out_request_no", sa.String(length=64), nullable=False),
        sa.Column("refund_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("refund_reason", sa.String(length=256), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("fund_change", sa.String(length=8), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["order_id"], ["billing_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_billing_refunds_order_id", "billing_refunds", ["order_id"])
    op.create_index("ix_billing_refunds_workspace_id", "billing_refunds", ["workspace_id"])
    op.create_index("ix_billing_refunds_out_trade_no", "billing_refunds", ["out_trade_no"])
    op.create_index("ix_billing_refunds_out_request_no", "billing_refunds", ["out_request_no"], unique=True)

    op.create_table(
        "workspace_plan_entitlements",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("plan_code", sa.String(length=64), nullable=False, server_default=sa.text("'free'")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("credits_balance", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_order_no", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_workspace_plan_entitlements_workspace_id",
        "workspace_plan_entitlements",
        ["workspace_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_plan_entitlements_workspace_id", table_name="workspace_plan_entitlements")
    op.drop_table("workspace_plan_entitlements")

    op.drop_index("ix_billing_refunds_out_request_no", table_name="billing_refunds")
    op.drop_index("ix_billing_refunds_out_trade_no", table_name="billing_refunds")
    op.drop_index("ix_billing_refunds_workspace_id", table_name="billing_refunds")
    op.drop_index("ix_billing_refunds_order_id", table_name="billing_refunds")
    op.drop_table("billing_refunds")

    op.drop_index("ix_billing_notify_events_out_trade_no", table_name="billing_notify_events")
    op.drop_index("ix_billing_notify_events_notify_id", table_name="billing_notify_events")
    op.drop_table("billing_notify_events")

    op.drop_index("ix_billing_orders_trade_no", table_name="billing_orders")
    op.drop_index("ix_billing_orders_out_trade_no", table_name="billing_orders")
    op.drop_index("ix_billing_orders_workspace_id", table_name="billing_orders")
    op.drop_table("billing_orders")
