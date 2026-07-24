"""Schemas for workspace data tables."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ColumnType = Literal["text", "number", "boolean", "date", "json"]
SortDirection = Literal["asc", "desc"]


class TableColumn(BaseModel):
    id: str | None = None
    name: str
    type: ColumnType = "text"
    required: bool = False
    unique: bool = False
    workflowGroupId: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Column name is required")
        if len(cleaned) > 80:
            raise ValueError("Column name cannot exceed 80 characters")
        return cleaned


class TableSchema(BaseModel):
    columns: list[TableColumn] = Field(default_factory=list)
    workflowGroups: list[dict[str, Any]] | None = None


class TableMetadata(BaseModel):
    columnWidths: dict[str, int] | None = None
    columnOrder: list[str] | None = None
    pinnedColumns: list[str] | None = None


class CreateTableRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str = ""
    definition: TableSchema = Field(alias="schema")
    metadata: TableMetadata | None = None
    initialRowCount: int = Field(default=0, ge=0, le=100)
    resourceScope: Literal["team", "personal"] = "team"


class UpdateTableRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    metadata: TableMetadata | None = None


class AddColumnRequest(BaseModel):
    column: TableColumn
    position: int | None = None


class UpdateColumnRequest(BaseModel):
    columnId: str
    updates: dict[str, Any]


class DeleteColumnRequest(BaseModel):
    columnId: str


class InsertRowRequest(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)
    position: int | None = None
    allowDraft: bool = False


class BatchInsertRowsRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=1000)


class UpdateRowRequest(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)


class BatchUpdateRowsRequest(BaseModel):
    updates: list[dict[str, Any]] = Field(min_length=1, max_length=1000)


class UpsertRowRequest(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)
    conflictTarget: str | None = None


class QueryRowsRequest(BaseModel):
    filter: dict[str, Any] | None = None
    sort: dict[str, SortDirection] | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)
    includeTotal: bool = True


class BulkRowsRequest(BaseModel):
    filter: dict[str, Any] = Field(default_factory=dict)
    data: dict[str, Any] | None = None
    rowIds: list[str] | None = None
    limit: int | None = Field(default=None, ge=1, le=10000)


class DataTableResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    workspaceId: str
    name: str
    description: str
    definition: TableSchema = Field(alias="schema")
    metadata: dict[str, Any]
    rowCount: int
    maxRows: int
    createdBy: str | None
    resourceScope: Literal["team", "personal"] = "team"
    archivedAt: str | None
    createdAt: str | None
    updatedAt: str | None


class DataTableRowResponse(BaseModel):
    id: str
    tableId: str
    data: dict[str, Any]
    position: int
    orderKey: str
    isDraft: bool = False
    createdAt: str | None
    updatedAt: str | None


class TableListResponse(BaseModel):
    tables: list[DataTableResponse]
    totalCount: int


class RowQueryResponse(BaseModel):
    rows: list[DataTableRowResponse]
    rowCount: int
    totalCount: int | None
    limit: int
    offset: int
