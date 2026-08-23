"""repair data table indexes and comments on stamped bootstrap databases

Revision ID: 20260823_0053
Revises: 20260823_0052
Create Date: 2026-08-23
"""

from alembic import op


revision = "20260823_0053"
down_revision = "20260823_0052"
branch_labels = None
depends_on = None


_COLUMN_COMMENTS = {
    "data_tables": {
        "id": "数据表唯一标识",
        "workspace_id": "所属工作区标识",
        "name": "数据表名称",
        "description": "数据表描述",
        "schema": "数据表字段定义与约束 JSON",
        "metadata": "数据表扩展元数据 JSON",
        "row_count": "当前数据行数量缓存",
        "max_rows": "允许的数据行数量上限",
        "created_by": "创建者用户标识",
        "resource_scope": "资源范围：team 或 private",
        "archived_at": "归档时间；为空表示未归档",
    },
    "data_table_rows": {
        "id": "数据行唯一标识",
        "table_id": "所属数据表标识",
        "workspace_id": "所属工作区标识",
        "data": "数据行单元格值 JSON",
        "position": "兼容旧版的整数排序位置",
        "order_key": "数据行稳定排序键",
        "is_draft": "是否为尚未完成必填字段校验的草稿行",
    },
}


def _comment(table: str, column: str, value: str) -> None:
    escaped = value.replace("'", "''")
    op.execute(f"COMMENT ON COLUMN {table}.{column} IS '{escaped}'")


def upgrade() -> None:
    # Older ZIP bootstrap databases were stamped past the original create-table
    # migration while omitting several indexes and comments. Reasserting the
    # canonical schema is safe for both stamped and migration-created databases.
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_tables_workspace_id ON data_tables (workspace_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_table_rows_table_id ON data_table_rows (table_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_table_rows_workspace_id ON data_table_rows (workspace_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_table_rows_table_position ON data_table_rows (table_id, position)")

    op.execute("COMMENT ON TABLE data_tables IS '工作区用户自定义数据表定义、字段结构与生命周期信息'")
    op.execute("COMMENT ON TABLE data_table_rows IS '工作区用户自定义数据表中的数据行'")
    for table, comments in _COLUMN_COMMENTS.items():
        for column, value in comments.items():
            _comment(table, column, value)


def downgrade() -> None:
    # This is an idempotent repair of objects already required since migration
    # 0019/0035. Removing them would corrupt correctly migrated databases.
    pass
