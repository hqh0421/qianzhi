"""Service layer for workspace data tables."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.libs.logging import get_logger
from app.core.file_system.visibility import visible_condition
from app.models.data_table import DataTable, DataTableRow
from app.schemas.data_table import (
    AddColumnRequest,
    DataTableResponse,
    DataTableRowResponse,
    TableColumn,
    TableSchema,
)

logger = get_logger("service.data_table")

COLUMN_TYPES = {"text", "number", "boolean", "date", "json"}
FILTER_OPERATORS = {
    "$eq", "$ne", "$gt", "$gte", "$lt", "$lte", "$in", "$nin",
    "$contains", "$ncontains", "$startsWith", "$endsWith", "$empty",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _dt(value: Any) -> str | None:
    return value.isoformat() if value else None


def _column_id() -> str:
    return f"col_{uuid.uuid4().hex[:10]}"


def _row_order(position: int) -> str:
    return f"{position:012d}"


def _normalize_name(value: str, label: str = "Name", max_len: int = 120) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail=f"{label} is required")
    if len(cleaned) > max_len:
        raise HTTPException(status_code=400, detail=f"{label} cannot exceed {max_len} characters")
    return cleaned


def _safe_csv_cell(value: Any) -> str:
    if value is None:
        text = ""
    elif isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


class DataTableService:
    """CRUD and query operations for user-defined tables."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_tables(
        self,
        workspace_id: str,
        *,
        search: str = "",
        include_archived: bool = False,
        offset: int = 0,
        limit: int = 100,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> tuple[list[DataTable], int]:
        stmt = select(DataTable).where(DataTable.workspace_id == workspace_id)
        # 12/4.2b：可见集合（team 全部 + 自己的 personal；管理员另可读成员 personal）
        if actor_user_id:
            stmt = stmt.where(
                visible_condition(DataTable, user_id=actor_user_id, admin_level=actor_is_owner_admin)
            )
        if not include_archived:
            stmt = stmt.where(DataTable.archived_at.is_(None))
        if search.strip():
            stmt = stmt.where(DataTable.name.ilike(f"%{search.strip()}%"))

        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        result = await self.session.execute(
            stmt.order_by(DataTable.updated_at.desc()).offset(offset).limit(limit)
        )
        return list(result.scalars().all()), int(total or 0)

    async def get_table(
        self,
        table_id: str,
        workspace_id: str,
        *,
        include_archived: bool = False,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> DataTable | None:
        stmt = select(DataTable).where(DataTable.id == table_id, DataTable.workspace_id == workspace_id)
        if actor_user_id:
            stmt = stmt.where(
                visible_condition(DataTable, user_id=actor_user_id, admin_level=actor_is_owner_admin)
            )
        if not include_archived:
            stmt = stmt.where(DataTable.archived_at.is_(None))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def require_table(self, table_id: str, workspace_id: str) -> DataTable:
        table = await self.get_table(table_id, workspace_id)
        if not table:
            raise HTTPException(status_code=404, detail="Data table not found")
        return table

    async def create_table(
        self,
        workspace_id: str,
        *,
        name: str,
        description: str = "",
        schema: TableSchema,
        metadata: dict[str, Any] | None = None,
        initial_row_count: int = 0,
        created_by: str | None = None,
        resource_scope: str = "team",
    ) -> DataTable:
        table_name = _normalize_name(name, "Table name")
        await self._ensure_unique_table_name(workspace_id, table_name)
        columns = self._normalize_columns([item.model_dump(by_alias=True) for item in schema.columns])
        table = DataTable(
            workspace_id=workspace_id,
            name=table_name,
            description=(description or "").strip(),
            schema={"columns": columns, "workflowGroups": schema.workflowGroups or []},
            meta=metadata or {},
            row_count=0,
            created_by=created_by,
            resource_scope=resource_scope if resource_scope in {"team", "personal"} else "team",
        )
        self.session.add(table)
        await self.session.flush()

        if initial_row_count:
            rows = [
                DataTableRow(
                    table_id=table.id,
                    workspace_id=workspace_id,
                    data={col["id"]: None for col in columns},
                    position=index,
                    order_key=_row_order(index),
                )
                for index in range(initial_row_count)
            ]
            self.session.add_all(rows)
            table.row_count = len(rows)
            await self.session.flush()
        await self.session.refresh(table)
        return table

    async def update_table(
        self,
        table_id: str,
        workspace_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> DataTable:
        table = await self.require_table(table_id, workspace_id)
        if name is not None:
            next_name = _normalize_name(name, "Table name")
            if next_name != table.name:
                await self._ensure_unique_table_name(workspace_id, next_name, exclude_id=table.id)
                table.name = next_name
        if description is not None:
            table.description = description.strip()
        if metadata is not None:
            table.meta = metadata
            flag_modified(table, "meta")
        await self.session.flush()
        await self.session.refresh(table)
        return table

    async def archive_table(self, table_id: str, workspace_id: str) -> None:
        table = await self.require_table(table_id, workspace_id)
        table.archived_at = _now()
        await self.session.flush()

    async def add_column(self, table_id: str, workspace_id: str, body: AddColumnRequest) -> DataTable:
        table = await self.require_table(table_id, workspace_id)
        schema = self._schema_dict(table)
        columns = list(schema.get("columns") or [])
        display_order = self._display_column_order(columns, table.meta or {})
        column = body.column.model_dump(by_alias=True)
        column["id"] = column.get("id") or _column_id()
        column["name"] = _normalize_name(column.get("name") or "", "Column name", 80)
        column["type"] = column.get("type") if column.get("type") in COLUMN_TYPES else "text"
        self._ensure_unique_column(columns, column["name"], column["id"])
        position = body.position if body.position is not None else len(columns)
        insert_at = max(0, min(position, len(columns)))
        columns.insert(insert_at, column)
        schema["columns"] = columns
        table.schema = schema
        flag_modified(table, "schema")
        table.meta = self._metadata_after_column_insert(table.meta or {}, display_order, self._column_key(column), insert_at)
        flag_modified(table, "meta")

        rows = await self._all_rows(table.id, workspace_id)
        for row in rows:
            data = dict(row.data or {})
            data.setdefault(column["id"], None)
            row.data = data
        await self.session.flush()
        await self.session.refresh(table)
        return table

    async def update_column(self, table_id: str, workspace_id: str, column_id: str, updates: dict[str, Any]) -> DataTable:
        table = await self.require_table(table_id, workspace_id)
        schema = self._schema_dict(table)
        columns = list(schema.get("columns") or [])
        column = self._find_column(columns, column_id)
        if not column:
            raise HTTPException(status_code=404, detail="Column not found")
        old_key = self._column_key(column)
        if "name" in updates:
            next_name = _normalize_name(str(updates.get("name") or ""), "Column name", 80)
            self._ensure_unique_column(columns, next_name, str(column.get("id") or column.get("name")))
            column["name"] = next_name
        if "type" in updates:
            if updates["type"] not in COLUMN_TYPES:
                raise HTTPException(status_code=400, detail="Unsupported column type")
            column["type"] = updates["type"]
        if "required" in updates:
            column["required"] = bool(updates["required"])
        if "unique" in updates:
            column["unique"] = bool(updates["unique"])
        schema["columns"] = columns
        table.schema = schema
        flag_modified(table, "schema")
        new_key = self._column_key(column)
        if new_key != old_key:
            table.meta = self._metadata_after_column_rename(table.meta or {}, old_key, new_key)
            flag_modified(table, "meta")
            rows = await self._all_rows(table.id, workspace_id)
            for row in rows:
                data = dict(row.data or {})
                if old_key in data:
                    if new_key not in data:
                        data[new_key] = data.pop(old_key)
                    else:
                        data.pop(old_key, None)
                    row.data = data
        await self.session.flush()
        await self.session.refresh(table)
        return table

    async def delete_column(self, table_id: str, workspace_id: str, column_id: str) -> DataTable:
        table = await self.require_table(table_id, workspace_id)
        schema = self._schema_dict(table)
        columns = list(schema.get("columns") or [])
        column = self._find_column(columns, column_id)
        if not column:
            raise HTTPException(status_code=404, detail="Column not found")
        storage_key = self._column_key(column)
        schema["columns"] = [item for item in columns if self._column_key(item) != storage_key]
        table.schema = schema
        flag_modified(table, "schema")
        table.meta = self._metadata_after_column_delete(table.meta or {}, storage_key)
        flag_modified(table, "meta")

        rows = await self._all_rows(table.id, workspace_id)
        for row in rows:
            data = dict(row.data or {})
            data.pop(storage_key, None)
            row.data = data
        await self.session.flush()
        await self.session.refresh(table)
        return table

    async def query_rows(
        self,
        table_id: str,
        workspace_id: str,
        *,
        filter_: dict[str, Any] | None = None,
        sort: dict[str, str] | None = None,
        offset: int = 0,
        limit: int = 100,
        include_total: bool = True,
    ) -> tuple[list[DataTableRow], int | None]:
        table = await self.require_table(table_id, workspace_id)
        rows = await self._all_rows(table.id, workspace_id)
        filtered = [row for row in rows if self._matches_filter(row, filter_ or {}, table)]
        sorted_rows = self._sort_rows(filtered, sort or {}, table)
        return sorted_rows[offset:offset + limit], len(filtered) if include_total else None

    async def insert_row(
        self,
        table_id: str,
        workspace_id: str,
        data: dict[str, Any],
        *,
        position: int | None = None,
        allow_draft: bool = False,
    ) -> DataTableRow:
        table = await self.require_table(table_id, workspace_id)
        if table.row_count >= table.max_rows:
            raise HTTPException(status_code=400, detail="Data table row limit reached")
        normalized = self._normalize_row_data(table, data, partial=allow_draft)
        if not allow_draft:
            await self._check_unique_values(table, normalized)
        next_position = position if position is not None else table.row_count
        row = DataTableRow(
            table_id=table.id,
            workspace_id=workspace_id,
            data=normalized,
            position=max(0, next_position),
            order_key=_row_order(max(0, next_position)),
            is_draft=allow_draft,
        )
        self.session.add(row)
        table.row_count += 1
        await self.session.flush()
        await self.session.refresh(row)
        return row

    async def batch_insert_rows(self, table_id: str, workspace_id: str, rows: list[dict[str, Any]]) -> list[DataTableRow]:
        inserted: list[DataTableRow] = []
        for item in rows:
            inserted.append(await self.insert_row(table_id, workspace_id, item))
        return inserted

    async def get_row(self, table_id: str, row_id: str, workspace_id: str) -> DataTableRow | None:
        stmt = select(DataTableRow).where(
            DataTableRow.id == row_id,
            DataTableRow.table_id == table_id,
            DataTableRow.workspace_id == workspace_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_row(self, table_id: str, row_id: str, workspace_id: str, data: dict[str, Any]) -> DataTableRow:
        table = await self.require_table(table_id, workspace_id)
        row = await self.get_row(table_id, row_id, workspace_id)
        if not row:
            raise HTTPException(status_code=404, detail="Data row not found")
        patch = self._normalize_row_data(table, data, partial=True)
        missing_in_patch = self._missing_required_columns(table, patch, only_keys=set(patch))
        if missing_in_patch:
            raise HTTPException(status_code=400, detail=f"Column {missing_in_patch[0]} is required")
        next_data = {**(row.data or {}), **patch}
        # 草稿可逐格填写；正式记录不得再次清空必填字段。
        if not row.is_draft and not self._required_columns_filled(table, next_data):
            missing = self._missing_required_columns(table, next_data)
            raise HTTPException(status_code=400, detail=f"Column {missing[0]} is required")
        is_draft = not self._required_columns_filled(table, next_data)
        if not is_draft:
            await self._check_unique_values(table, next_data, skip_row_id=row.id)
        row.data = next_data
        row.is_draft = is_draft
        await self.session.flush()
        await self.session.refresh(row)
        return row

    async def upsert_row(
        self,
        table_id: str,
        workspace_id: str,
        data: dict[str, Any],
        *,
        conflict_target: str | None = None,
    ) -> tuple[DataTableRow, str]:
        table = await self.require_table(table_id, workspace_id)
        columns = self._columns(table)
        unique_columns = [col for col in columns if col.get("unique")]
        target = self._find_column(columns, conflict_target or "") if conflict_target else (unique_columns[0] if len(unique_columns) == 1 else None)
        if not target:
            raise HTTPException(status_code=400, detail="Upsert requires one unique column or conflictTarget")
        key = self._column_key(target)
        normalized = self._normalize_row_data(table, data, partial=False)
        value = normalized.get(key)
        rows = await self._all_rows(table.id, workspace_id)
        for row in rows:
            if (row.data or {}).get(key) == value:
                next_data = {**(row.data or {}), **normalized}
                await self._check_unique_values(table, next_data, skip_row_id=row.id)
                row.data = next_data
                await self.session.flush()
                await self.session.refresh(row)
                return row, "update"
        return await self.insert_row(table_id, workspace_id, normalized), "insert"

    async def delete_row(self, table_id: str, row_id: str, workspace_id: str) -> bool:
        table = await self.require_table(table_id, workspace_id)
        row = await self.get_row(table_id, row_id, workspace_id)
        if not row:
            return False
        await self.session.delete(row)
        table.row_count = max(0, table.row_count - 1)
        await self.session.flush()
        return True

    async def update_rows_by_filter(
        self,
        table_id: str,
        workspace_id: str,
        filter_: dict[str, Any],
        data: dict[str, Any],
        *,
        limit: int | None = None,
    ) -> tuple[int, list[str]]:
        table = await self.require_table(table_id, workspace_id)
        patch = self._normalize_row_data(table, data, partial=True)
        rows = [row for row in await self._all_rows(table.id, workspace_id) if self._matches_filter(row, filter_, table)]
        if limit:
            rows = rows[:limit]
        for row in rows:
            next_data = {**(row.data or {}), **patch}
            missing = self._missing_required_columns(table, next_data)
            if missing:
                raise HTTPException(status_code=400, detail=f"Column {missing[0]} is required")
            await self._check_unique_values(table, next_data, skip_row_id=row.id)
            row.data = next_data
            row.is_draft = False
        await self.session.flush()
        return len(rows), [row.id for row in rows]

    async def delete_rows_by_filter(
        self,
        table_id: str,
        workspace_id: str,
        filter_: dict[str, Any] | None = None,
        *,
        row_ids: list[str] | None = None,
        limit: int | None = None,
    ) -> tuple[int, list[str]]:
        table = await self.require_table(table_id, workspace_id)
        if row_ids:
            rows = [
                row for row in await self._all_rows(table.id, workspace_id)
                if row.id in set(row_ids)
            ]
        else:
            rows = [row for row in await self._all_rows(table.id, workspace_id) if self._matches_filter(row, filter_ or {}, table)]
        if limit:
            rows = rows[:limit]
        for row in rows:
            await self.session.delete(row)
        table.row_count = max(0, table.row_count - len(rows))
        await self.session.flush()
        return len(rows), [row.id for row in rows]

    async def import_csv(
        self,
        workspace_id: str,
        *,
        file_name: str,
        content: str,
        created_by: str | None = None,
    ) -> DataTable:
        reader = csv.DictReader(io.StringIO(content))
        headers = list(reader.fieldnames or [])
        if not headers:
            raise HTTPException(status_code=400, detail="CSV file is missing a header row")
        raw_rows = [dict(row) for row in reader]
        columns = [
            TableColumn(id=_column_id(), name=header.strip() or f"column_{index + 1}", type=self._infer_column_type(header, raw_rows))
            for index, header in enumerate(headers)
        ]
        table = await self.create_table(
            workspace_id,
            name=(file_name.rsplit(".", 1)[0] or "imported_table")[:120],
            description="Created from CSV import",
            schema=TableSchema(columns=columns),
            created_by=created_by,
        )
        name_to_id = {col.name: col.id for col in columns}
        for raw in raw_rows[: table.max_rows]:
            await self.insert_row(
                table.id,
                workspace_id,
                {name_to_id.get(key, key): value for key, value in raw.items()},
            )
        return table

    async def import_csv_into_table(
        self,
        table_id: str,
        workspace_id: str,
        *,
        content: str,
    ) -> tuple[DataTable, int]:
        table = await self.require_table(table_id, workspace_id)
        reader = csv.DictReader(io.StringIO(content))
        headers = list(reader.fieldnames or [])
        if not headers:
            raise HTTPException(status_code=400, detail="CSV file is missing a header row")

        schema = self._schema_dict(table)
        columns = list(schema.get("columns") or [])
        existing_by_name = {str(column.get("name") or "").strip().lower(): column for column in columns}
        new_columns: list[dict[str, Any]] = []
        for index, header in enumerate(headers):
            name = (header or "").strip() or f"column_{index + 1}"
            if name.lower() in existing_by_name:
                continue
            column = {
                "id": _column_id(),
                "name": _normalize_name(name, "Column name", 80),
                "type": "text",
                "required": False,
                "unique": False,
            }
            self._ensure_unique_column(columns + new_columns, column["name"], column["id"])
            new_columns.append(column)
            existing_by_name[column["name"].lower()] = column

        if new_columns:
            columns.extend(new_columns)
            schema["columns"] = columns
            table.schema = schema
            existing_rows = await self._all_rows(table.id, workspace_id)
            for row in existing_rows:
                data = dict(row.data or {})
                for column in new_columns:
                    data.setdefault(column["id"], None)
                row.data = data
            await self.session.flush()

        inserted_count = 0
        for raw in reader:
            if table.row_count >= table.max_rows:
                break
            row_data: dict[str, Any] = {}
            for header, value in raw.items():
                column = existing_by_name.get(str(header or "").strip().lower())
                if column:
                    row_data[self._column_key(column)] = value
            await self.insert_row(table.id, workspace_id, row_data)
            inserted_count += 1
        await self.session.refresh(table)
        return table, inserted_count

    async def export_csv(self, table_id: str, workspace_id: str) -> str:
        table = await self.require_table(table_id, workspace_id)
        columns = self._columns(table)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow([col.get("name") for col in columns])
        for row in await self._all_rows(table.id, workspace_id):
            writer.writerow([_safe_csv_cell((row.data or {}).get(self._column_key(col))) for col in columns])
        return output.getvalue()

    async def _ensure_unique_table_name(self, workspace_id: str, name: str, exclude_id: str | None = None) -> None:
        stmt = select(DataTable).where(
            DataTable.workspace_id == workspace_id,
            DataTable.name == name,
            DataTable.archived_at.is_(None),
        )
        if exclude_id:
            stmt = stmt.where(DataTable.id != exclude_id)
        if (await self.session.execute(stmt)).scalar_one_or_none():
            raise HTTPException(status_code=409, detail="A data table with this name already exists")

    async def _all_rows(self, table_id: str, workspace_id: str) -> list[DataTableRow]:
        result = await self.session.execute(
            select(DataTableRow)
            .where(DataTableRow.table_id == table_id, DataTableRow.workspace_id == workspace_id)
            .order_by(DataTableRow.position.asc(), DataTableRow.created_at.asc())
        )
        return list(result.scalars().all())

    def _schema_dict(self, table: DataTable) -> dict[str, Any]:
        schema = dict(table.schema or {})
        schema["columns"] = [dict(column) for column in schema.get("columns") or []]
        schema["workflowGroups"] = [dict(group) for group in schema.get("workflowGroups") or []]
        return schema

    def _columns(self, table: DataTable) -> list[dict[str, Any]]:
        return list(self._schema_dict(table).get("columns") or [])

    def _column_key(self, column: dict[str, Any]) -> str:
        return str(column.get("id") or column.get("name") or "")

    def _find_column(self, columns: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
        if not key:
            return None
        for column in columns:
            if key in {str(column.get("id") or ""), str(column.get("name") or "")}:
                return column
        return None

    def _display_column_order(self, columns: list[dict[str, Any]], metadata: dict[str, Any]) -> list[str]:
        by_key = {self._column_key(column): column for column in columns}
        ordered: list[str] = []
        for key in list(metadata.get("columnOrder") or []) + [self._column_key(column) for column in columns]:
            if key in by_key and key not in ordered:
                ordered.append(key)

        pinned = set(metadata.get("pinnedColumns") or [])
        return [key for key in ordered if key in pinned] + [key for key in ordered if key not in pinned]

    def _metadata_after_column_insert(
        self,
        metadata: dict[str, Any],
        current_order: list[str],
        new_key: str,
        position: int,
    ) -> dict[str, Any]:
        next_order = [key for key in current_order if key != new_key]
        next_order.insert(max(0, min(position, len(next_order))), new_key)
        return {**metadata, "columnOrder": next_order}

    def _metadata_after_column_delete(self, metadata: dict[str, Any], column_key: str) -> dict[str, Any]:
        next_metadata = dict(metadata)
        if isinstance(next_metadata.get("columnOrder"), list):
            next_metadata["columnOrder"] = [key for key in next_metadata["columnOrder"] if key != column_key]
        if isinstance(next_metadata.get("pinnedColumns"), list):
            next_metadata["pinnedColumns"] = [key for key in next_metadata["pinnedColumns"] if key != column_key]
        if isinstance(next_metadata.get("columnWidths"), dict):
            next_metadata["columnWidths"] = {
                key: value for key, value in next_metadata["columnWidths"].items() if key != column_key
            }
        return next_metadata

    def _metadata_after_column_rename(self, metadata: dict[str, Any], old_key: str, new_key: str) -> dict[str, Any]:
        next_metadata = dict(metadata)
        if isinstance(next_metadata.get("columnOrder"), list):
            next_metadata["columnOrder"] = [
                new_key if key == old_key else key for key in next_metadata["columnOrder"]
            ]
        if isinstance(next_metadata.get("pinnedColumns"), list):
            next_metadata["pinnedColumns"] = [
                new_key if key == old_key else key for key in next_metadata["pinnedColumns"]
            ]
        if isinstance(next_metadata.get("columnWidths"), dict):
            widths = dict(next_metadata["columnWidths"])
            if old_key in widths:
                widths[new_key] = widths.pop(old_key)
            next_metadata["columnWidths"] = widths
        return next_metadata

    def _normalize_columns(self, columns: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for item in columns:
            column = dict(item)
            column["id"] = column.get("id") or _column_id()
            column["name"] = _normalize_name(str(column.get("name") or ""), "Column name", 80)
            column["type"] = column.get("type") if column.get("type") in COLUMN_TYPES else "text"
            column["required"] = bool(column.get("required", False))
            column["unique"] = bool(column.get("unique", False))
            self._ensure_unique_column(normalized, column["name"], column["id"])
            normalized.append(column)
        if not normalized:
            raise HTTPException(status_code=400, detail="A data table requires at least one column")
        return normalized

    def _ensure_unique_column(self, columns: list[dict[str, Any]], name: str, column_id: str) -> None:
        for column in columns:
            if self._column_key(column) == column_id:
                continue
            if str(column.get("name") or "").lower() == name.lower():
                raise HTTPException(status_code=409, detail="A column with this name already exists")

    def _normalize_row_data(self, table: DataTable, data: dict[str, Any], *, partial: bool) -> dict[str, Any]:
        columns = self._columns(table)
        output: dict[str, Any] = {}
        for key, value in (data or {}).items():
            column = self._find_column(columns, key)
            if not column:
                continue
            output[self._column_key(column)] = self._coerce_value(value, str(column.get("type") or "text"))
        if not partial:
            for column in columns:
                key = self._column_key(column)
                output.setdefault(key, None)
            missing = self._missing_required_columns(table, output)
            if missing:
                raise HTTPException(status_code=400, detail=f"Column {missing[0]} is required")
        return output

    def _required_columns_filled(self, table: DataTable, data: dict[str, Any]) -> bool:
        return not self._missing_required_columns(table, data)

    def _missing_required_columns(
        self,
        table: DataTable,
        data: dict[str, Any],
        *,
        only_keys: set[str] | None = None,
    ) -> list[str]:
        missing: list[str] = []
        for column in self._columns(table):
            key = self._column_key(column)
            if not column.get("required") or (only_keys is not None and key not in only_keys):
                continue
            value = data.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(str(column.get("name") or key))
        return missing

    async def _check_unique_values(self, table: DataTable, data: dict[str, Any], *, skip_row_id: str | None = None) -> None:
        unique_columns = [column for column in self._columns(table) if column.get("unique")]
        if not unique_columns:
            return
        existing_rows = await self._all_rows(table.id, table.workspace_id)
        for column in unique_columns:
            key = self._column_key(column)
            value = data.get(key)
            if value is None or value == "":
                continue
            for row in existing_rows:
                if row.id == skip_row_id:
                    continue
                if (row.data or {}).get(key) == value:
                    raise HTTPException(status_code=409, detail=f"Column {column.get('name')} must be unique")

    def _coerce_value(self, value: Any, column_type: str) -> Any:
        if value is None or value == "":
            return None
        if column_type == "number":
            try:
                return float(value) if "." in str(value) else int(value)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"Number column does not accept value: {value}")
        if column_type == "boolean":
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in {"true", "1", "yes", "y"}:
                return True
            if text in {"false", "0", "no", "n"}:
                return False
            raise HTTPException(status_code=400, detail=f"Boolean column does not accept value: {value}")
        if column_type == "json":
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    return value
            return value
        return str(value) if column_type in {"text", "date"} else value

    def _matches_filter(self, row: DataTableRow, filter_: dict[str, Any], table: DataTable) -> bool:
        if not filter_:
            return True
        if "$and" in filter_:
            return all(self._matches_filter(row, item, table) for item in filter_.get("$and") or [])
        if "$or" in filter_:
            return any(self._matches_filter(row, item, table) for item in filter_.get("$or") or [])
        return all(self._matches_condition(row, key, expected, table) for key, expected in filter_.items() if not key.startswith("$"))

    def _matches_condition(self, row: DataTableRow, key: str, expected: Any, table: DataTable) -> bool:
        actual = self._row_value(row, key, table)
        if isinstance(expected, dict) and any(op in expected for op in FILTER_OPERATORS):
            return all(self._compare(actual, op, operand) for op, operand in expected.items())
        return self._compare(actual, "$eq", expected)

    def _compare(self, actual: Any, op: str, expected: Any) -> bool:
        if op == "$empty":
            empty = actual is None or actual == ""
            return empty is bool(expected)
        if op == "$eq":
            return actual == expected
        if op == "$ne":
            return actual != expected
        if op == "$in":
            return actual in (expected or [])
        if op == "$nin":
            return actual not in (expected or [])
        if op in {"$contains", "$ncontains", "$startsWith", "$endsWith"}:
            haystack = str(actual or "").lower()
            needle = str(expected or "").lower()
            if op == "$contains":
                return needle in haystack
            if op == "$ncontains":
                return needle not in haystack
            if op == "$startsWith":
                return haystack.startswith(needle)
            return haystack.endswith(needle)
        try:
            left = float(actual) if isinstance(actual, (int, float, str)) and str(actual).replace(".", "", 1).lstrip("-").isdigit() else str(actual or "")
            right = float(expected) if isinstance(expected, (int, float, str)) and str(expected).replace(".", "", 1).lstrip("-").isdigit() else str(expected or "")
        except Exception:
            left, right = str(actual or ""), str(expected or "")
        if op == "$gt":
            return left > right
        if op == "$gte":
            return left >= right
        if op == "$lt":
            return left < right
        if op == "$lte":
            return left <= right
        return False

    def _row_value(self, row: DataTableRow, key: str, table: DataTable) -> Any:
        if key == "id":
            return row.id
        if key == "createdAt":
            return _dt(row.created_at)
        if key == "updatedAt":
            return _dt(row.updated_at)
        column = self._find_column(self._columns(table), key)
        return (row.data or {}).get(self._column_key(column)) if column else None

    def _sort_rows(self, rows: list[DataTableRow], sort: dict[str, str], table: DataTable) -> list[DataTableRow]:
        sorted_rows = list(rows)
        for key, direction in reversed(list(sort.items())):
            reverse = direction == "desc"
            sorted_rows.sort(key=lambda row: self._sort_key(self._row_value(row, key, table)), reverse=reverse)
        return sorted_rows

    def _sort_key(self, value: Any) -> tuple[int, str]:
        if value is None:
            return (1, "")
        return (0, str(value).lower())

    def _infer_column_type(self, header: str, rows: list[dict[str, Any]]) -> str:
        values = [row.get(header) for row in rows[:50] if row.get(header) not in {None, ""}]
        if values and all(str(value).strip().lower() in {"true", "false", "0", "1"} for value in values):
            return "boolean"
        if values:
            try:
                for value in values:
                    float(str(value))
                return "number"
            except ValueError:
                pass
        return "text"


def table_to_response(table: DataTable) -> DataTableResponse:
    return DataTableResponse(
        id=table.id,
        workspaceId=table.workspace_id,
        name=table.name,
        description=table.description or "",
        definition=TableSchema.model_validate(table.schema or {"columns": []}),
        metadata=table.meta or {},
        rowCount=table.row_count or 0,
        maxRows=table.max_rows or 0,
        createdBy=table.created_by,
        resourceScope=table.resource_scope or "team",
        archivedAt=_dt(table.archived_at),
        createdAt=_dt(table.created_at),
        updatedAt=_dt(table.updated_at),
    )


def row_to_response(row: DataTableRow) -> DataTableRowResponse:
    return DataTableRowResponse(
        id=row.id,
        tableId=row.table_id,
        data=row.data or {},
        position=row.position,
        orderKey=row.order_key or _row_order(row.position),
        isDraft=row.is_draft,
        createdAt=_dt(row.created_at),
        updatedAt=_dt(row.updated_at),
    )
