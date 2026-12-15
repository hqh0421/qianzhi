"""Add private business delivery receipt bindings.

Revision ID: 20261215_0079
Revises: 20261213_0078
"""

import sqlalchemy as sa
from alembic import op

revision = "20261215_0079"
down_revision = "20261213_0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_delivery_receipts",
        sa.Column("workspace_id", sa.String(64), primary_key=True),
        sa.Column("action_id", sa.String(128), primary_key=True),
        sa.Column("business_tenant_id", sa.String(128), nullable=False),
        sa.Column("object_type", sa.String(64), nullable=False),
        sa.Column("object_id", sa.String(128), nullable=False),
        sa.Column("business_period", sa.String(128), nullable=False),
        sa.Column("plan_id", sa.String(64), nullable=False),
        sa.Column("plan_revision", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(71), nullable=False),
        sa.Column("manual_review", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("receipt_id", sa.String(128), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("workspace_id", "run_id", name="uq_bdr_workspace_run"),
        sa.UniqueConstraint("business_tenant_id", "action_id", name="uq_bdr_tenant_action"),
        sa.UniqueConstraint(
            "business_tenant_id", "object_type", "object_id", "business_period",
            name="uq_bdr_tenant_object_period",
        ),
        sa.UniqueConstraint("business_tenant_id", "receipt_id", name="uq_bdr_tenant_receipt"),
        sa.CheckConstraint("plan_revision >= 1", name="ck_bdr_revision"),
        sa.CheckConstraint("NOT manual_review OR receipt_id IS NULL", name="ck_bdr_review_pending"),
        sa.CheckConstraint(
            "(receipt_id IS NULL) = (accepted_at IS NULL)", name="ck_bdr_complete_receipt",
        ),
    )


def downgrade() -> None:
    op.drop_table("business_delivery_receipts")
