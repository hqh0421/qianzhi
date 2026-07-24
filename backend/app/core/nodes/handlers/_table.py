"""Data table workflow node handler."""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template
from app.services.data_table_service import DataTableService, row_to_response, table_to_response


class TableNodeHandler(BaseNodeHandler):
    node_type = "table"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        if context.session is None:
            error = "Table node requires a database session."
            return NodeExecutionResult(status="failed", output=error, error=error, inputs=context.inputs)

        config = self.config(context)
        operation = str(config.get("operation") or "query_rows")
        table_id = str(config.get("tableId") or config.get("table_id") or "").strip()
        if not table_id:
            error = "Table node requires tableId."
            return NodeExecutionResult(status="failed", output=error, error=error, inputs=context.inputs)

        service = DataTableService(context.session)
        try:
            outputs = await self._execute_operation(service, context, config, operation, table_id)
            output_text = self._summarize(operation, outputs)
            return NodeExecutionResult(
                output=output_text,
                inputs={"operation": operation, "tableId": table_id},
                outputs=outputs,
            )
        except Exception as exc:
            error = str(exc)
            return NodeExecutionResult(
                status="failed",
                output=f"Table node failed: {error}",
                error=error,
                inputs={"operation": operation, "tableId": table_id},
            )

    async def _execute_operation(
        self,
        service: DataTableService,
        context: NodeExecutionContext,
        config: dict[str, Any],
        operation: str,
        table_id: str,
    ) -> dict[str, Any]:
        workspace_id = context.workspace_id
        if operation == "get_schema":
            table = await service.require_table(table_id, workspace_id)
            return {"success": True, "table": table_to_response(table).model_dump(by_alias=True)}

        if operation == "get_row":
            row_id = str(self._render_value(config.get("rowId") or config.get("row_id") or "", context)).strip()
            row = await service.get_row(table_id, row_id, workspace_id)
            if not row:
                return {"success": False, "row": None, "error": "Data row not found"}
            return {"success": True, "row": row_to_response(row).model_dump(by_alias=True)}

        if operation == "query_rows":
            rows, total = await service.query_rows(
                table_id,
                workspace_id,
                filter_=self._render_json(config.get("filter"), context, {}),
                sort=self._render_json(config.get("sort"), context, {}),
                limit=int(config.get("limit") or 100),
                offset=int(config.get("offset") or 0),
                include_total=True,
            )
            return {
                "success": True,
                "rows": [row_to_response(row).model_dump(by_alias=True) for row in rows],
                "rowCount": len(rows),
                "totalCount": total,
            }

        if operation == "insert_row":
            row = await service.insert_row(
                table_id,
                workspace_id,
                self._render_json(config.get("rowData") or config.get("data"), context, {}),
            )
            return {"success": True, "row": row_to_response(row).model_dump(by_alias=True)}

        if operation == "batch_insert_rows":
            rows_data = self._render_json(config.get("rowsData") or config.get("rows"), context, [])
            if not isinstance(rows_data, list):
                raise ValueError("rowsData must be an array")
            rows = await service.batch_insert_rows(table_id, workspace_id, rows_data)
            return {
                "success": True,
                "insertedCount": len(rows),
                "rows": [row_to_response(row).model_dump(by_alias=True) for row in rows],
            }

        if operation == "upsert_row":
            row, action = await service.upsert_row(
                table_id,
                workspace_id,
                self._render_json(config.get("rowData") or config.get("data"), context, {}),
                conflict_target=str(config.get("conflictTarget") or "").strip() or None,
            )
            return {"success": True, "operation": action, "row": row_to_response(row).model_dump(by_alias=True)}

        if operation == "update_row":
            row_id = str(self._render_value(config.get("rowId") or config.get("row_id") or "", context)).strip()
            row = await service.update_row(
                table_id,
                row_id,
                workspace_id,
                self._render_json(config.get("rowData") or config.get("data"), context, {}),
            )
            return {"success": True, "row": row_to_response(row).model_dump(by_alias=True)}

        if operation == "update_rows_by_filter":
            count, ids = await service.update_rows_by_filter(
                table_id,
                workspace_id,
                self._render_json(config.get("filter"), context, {}),
                self._render_json(config.get("rowData") or config.get("data"), context, {}),
                limit=int(config.get("limit")) if config.get("limit") else None,
            )
            return {"success": True, "updatedCount": count, "updatedRowIds": ids}

        if operation == "delete_row":
            row_id = str(self._render_value(config.get("rowId") or config.get("row_id") or "", context)).strip()
            deleted = await service.delete_row(table_id, row_id, workspace_id)
            return {"success": True, "deletedCount": 1 if deleted else 0}

        if operation == "delete_rows_by_filter":
            count, ids = await service.delete_rows_by_filter(
                table_id,
                workspace_id,
                self._render_json(config.get("filter"), context, {}),
                limit=int(config.get("limit")) if config.get("limit") else None,
            )
            return {"success": True, "deletedCount": count, "deletedRowIds": ids}

        raise ValueError(f"Unsupported Table operation: {operation}")

    def _render_value(self, value: Any, context: NodeExecutionContext) -> Any:
        if isinstance(value, str):
            return render_template(value, context.user_input, context.step_outputs, context.variables)
        return value

    def _render_json(self, value: Any, context: NodeExecutionContext, fallback: Any) -> Any:
        rendered = self._render_value(value, context)
        if rendered is None or rendered == "":
            return fallback
        if isinstance(rendered, (dict, list)):
            return rendered
        if isinstance(rendered, str):
            return json.loads(rendered)
        return rendered

    def _summarize(self, operation: str, outputs: dict[str, Any]) -> str:
        if operation == "query_rows":
            return f"Table query completed: returned {outputs.get('rowCount', 0)} rows, total {outputs.get('totalCount', 0)} rows."
        if operation == "get_schema":
            table = outputs.get("table") or {}
            return f"Table schema: {table.get('name', '')}"
        for key in ("insertedCount", "updatedCount", "deletedCount"):
            if key in outputs:
                return f"Table operation completed: {key}={outputs[key]}"
        return "Table operation completed."
