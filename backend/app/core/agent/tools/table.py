"""Agent tool for workspace data tables."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.common import BaseSchema
from app.services.data_table_service import DataTableService, row_to_response, table_to_response

TableOperation = Literal[
    "list_tables",
    "get_schema",
    "query_rows",
    "get_row",
    "insert_row",
    "batch_insert_rows",
    "upsert_row",
    "update_row",
    "update_rows_by_filter",
    "delete_row",
    "delete_rows_by_filter",
]


class TableToolInput(BaseSchema):
    operation: TableOperation = Field(description="数据表操作类型")
    workspaceId: str = Field(description="当前工作区 ID")
    tableId: str | None = Field(default=None, description="目标数据表 ID")
    rowId: str | None = Field(default=None, description="目标数据行 ID")
    filter: dict[str, Any] | None = Field(default=None, description="筛选表达式")
    sort: dict[str, str] | None = Field(default=None, description="排序表达式")
    data: dict[str, Any] | None = Field(default=None, description="单行数据或更新补丁")
    rows: list[dict[str, Any]] | None = Field(default=None, description="批量插入的数据行")
    conflictTarget: str | None = Field(default=None, description="upsert 使用的唯一列")
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


async def execute_table_tool(payload: dict[str, Any], session) -> AgentToolExecutionResult:
    if session is None:
        return AgentToolExecutionResult(ok=False, summary="table tool requires a database session", errors=["missing session"])
    workspace_id = str(payload.get("workspaceId") or "")
    operation = str(payload.get("operation") or "list_tables")
    table_id = payload.get("tableId")
    service = DataTableService(session)

    if operation == "list_tables":
        tables, total = await service.list_tables(workspace_id, limit=min(int(payload.get("limit") or 100), 200))
        return AgentToolExecutionResult(
            ok=True,
            summary=f"Found {total} data tables.",
            data={"tables": [table_to_response(table).model_dump(by_alias=True) for table in tables], "totalCount": total},
        )

    if not table_id:
        return AgentToolExecutionResult(ok=False, summary="Missing tableId", errors=["tableId is required"])

    if operation == "get_schema":
        table = await service.require_table(str(table_id), workspace_id)
        return AgentToolExecutionResult(ok=True, summary=f"Loaded table schema: {table.name}", data={"table": table_to_response(table).model_dump(by_alias=True)})

    if operation == "query_rows":
        rows, total = await service.query_rows(
            str(table_id),
            workspace_id,
            filter_=payload.get("filter") or {},
            sort=payload.get("sort") or {},
            limit=int(payload.get("limit") or 100),
            offset=int(payload.get("offset") or 0),
        )
        return AgentToolExecutionResult(
            ok=True,
            summary=f"Query completed: returned {len(rows)} rows, total {total} rows.",
            data={"rows": [row_to_response(row).model_dump(by_alias=True) for row in rows], "rowCount": len(rows), "totalCount": total},
        )

    if operation == "get_row":
        row = await service.get_row(str(table_id), str(payload.get("rowId") or ""), workspace_id)
        return AgentToolExecutionResult(
            ok=bool(row),
            summary="Loaded row." if row else "Data row not found.",
            data={"row": row_to_response(row).model_dump(by_alias=True) if row else None},
        )

    if operation == "insert_row":
        row = await service.insert_row(str(table_id), workspace_id, payload.get("data") or {})
        return AgentToolExecutionResult(ok=True, summary="Inserted 1 row.", data={"row": row_to_response(row).model_dump(by_alias=True)})

    if operation == "batch_insert_rows":
        rows = await service.batch_insert_rows(str(table_id), workspace_id, payload.get("rows") or [])
        return AgentToolExecutionResult(ok=True, summary=f"Inserted {len(rows)} rows.", data={"insertedCount": len(rows)})

    if operation == "upsert_row":
        row, action = await service.upsert_row(str(table_id), workspace_id, payload.get("data") or {}, conflict_target=payload.get("conflictTarget"))
        return AgentToolExecutionResult(ok=True, summary=f"Upsert completed: {action}.", data={"operation": action, "row": row_to_response(row).model_dump(by_alias=True)})

    if operation == "update_row":
        row = await service.update_row(str(table_id), str(payload.get("rowId") or ""), workspace_id, payload.get("data") or {})
        return AgentToolExecutionResult(ok=True, summary="Updated 1 row.", data={"row": row_to_response(row).model_dump(by_alias=True)})

    if operation == "update_rows_by_filter":
        count, ids = await service.update_rows_by_filter(str(table_id), workspace_id, payload.get("filter") or {}, payload.get("data") or {}, limit=payload.get("limit"))
        return AgentToolExecutionResult(ok=True, summary=f"Updated {count} rows.", data={"updatedCount": count, "updatedRowIds": ids})

    if operation == "delete_row":
        deleted = await service.delete_row(str(table_id), str(payload.get("rowId") or ""), workspace_id)
        return AgentToolExecutionResult(ok=True, summary=f"Deleted {1 if deleted else 0} rows.", data={"deletedCount": 1 if deleted else 0})

    if operation == "delete_rows_by_filter":
        count, ids = await service.delete_rows_by_filter(str(table_id), workspace_id, payload.get("filter") or {}, limit=payload.get("limit"))
        return AgentToolExecutionResult(ok=True, summary=f"Deleted {count} rows.", data={"deletedCount": count, "deletedRowIds": ids})

    return AgentToolExecutionResult(ok=False, summary=f"Unsupported table operation: {operation}", errors=[operation])


def register_table_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="table",
            title="工作区数据表",
            description="列出、查询、插入、更新和删除工作区数据表中的数据行。",
            category="data",
            input_model=TableToolInput,
            executor=execute_table_tool,
            defer_loading=False,
            exposed=True,
        )
    )
