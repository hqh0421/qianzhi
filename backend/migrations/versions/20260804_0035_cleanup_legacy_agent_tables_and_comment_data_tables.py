"""remove unused legacy agent tables and document user data tables

Revision ID: 20260804_0035
Revises: 20260803_0034
Create Date: 2026-08-04
"""

from alembic import op

revision = "20260804_0035"
down_revision = "20260803_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # These tables belong to the retired database bootstrap. The current
    # Agent implementation is code-registered and has no ORM or API path
    # that reads or writes either table.
    op.execute("DROP TABLE IF EXISTS agent_runs")
    op.execute("DROP TABLE IF EXISTS agents")

    op.execute("COMMENT ON TABLE data_tables IS '工作区用户自定义数据表定义、字段结构与生命周期信息'")
    op.execute("COMMENT ON COLUMN data_tables.id IS '数据表唯一标识'")
    op.execute("COMMENT ON COLUMN data_tables.workspace_id IS '所属工作区标识'")
    op.execute("COMMENT ON COLUMN data_tables.name IS '数据表名称'")
    op.execute("COMMENT ON COLUMN data_tables.description IS '数据表描述'")
    op.execute("COMMENT ON COLUMN data_tables.schema IS '数据表字段定义与约束 JSON'")
    op.execute("COMMENT ON COLUMN data_tables.metadata IS '数据表扩展元数据 JSON'")
    op.execute("COMMENT ON COLUMN data_tables.row_count IS '当前数据行数量缓存'")
    op.execute("COMMENT ON COLUMN data_tables.max_rows IS '允许的数据行数量上限'")
    op.execute("COMMENT ON COLUMN data_tables.created_by IS '创建者用户标识'")
    op.execute("COMMENT ON COLUMN data_tables.resource_scope IS '资源范围：team 或 private'")
    op.execute("COMMENT ON COLUMN data_tables.archived_at IS '归档时间；为空表示未归档'")

    op.execute("COMMENT ON TABLE data_table_rows IS '工作区用户自定义数据表中的数据行'")
    op.execute("COMMENT ON COLUMN data_table_rows.id IS '数据行唯一标识'")
    op.execute("COMMENT ON COLUMN data_table_rows.table_id IS '所属数据表标识'")
    op.execute("COMMENT ON COLUMN data_table_rows.workspace_id IS '所属工作区标识'")
    op.execute("COMMENT ON COLUMN data_table_rows.data IS '数据行单元格值 JSON'")
    op.execute("COMMENT ON COLUMN data_table_rows.position IS '兼容旧版的整数排序位置'")
    op.execute("COMMENT ON COLUMN data_table_rows.order_key IS '数据行稳定排序键'")
    op.execute("COMMENT ON COLUMN data_table_rows.is_draft IS '是否为尚未完成必填字段校验的草稿行'")


def downgrade() -> None:
    # The retired tables cannot be reconstructed without their historical
    # data contract. Their removal is intentionally irreversible.
    op.execute("COMMENT ON TABLE data_tables IS NULL")
    op.execute("COMMENT ON TABLE data_table_rows IS NULL")
