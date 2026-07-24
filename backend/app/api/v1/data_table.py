"""Data table API routes."""

from __future__ import annotations

import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.data_table import (
    AddColumnRequest,
    BatchInsertRowsRequest,
    BatchUpdateRowsRequest,
    BulkRowsRequest,
    CreateTableRequest,
    DataTableResponse,
    DeleteColumnRequest,
    InsertRowRequest,
    QueryRowsRequest,
    RowQueryResponse,
    TableListResponse,
    UpdateColumnRequest,
    UpdateRowRequest,
    UpdateTableRequest,
    UpsertRowRequest,
)
from app.services import identity_service
from app.services.data_table_service import DataTableService, row_to_response, table_to_response

logger = get_logger("api.data_table")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


async def _audit(context: WorkspaceContext, *, action: str, resource_id: str | None, metadata: dict | None = None) -> None:
    try:
        async with session_factory.create_session() as session:
            await identity_service.append_audit_log(
                session,
                workspace_id=context.workspace_id,
                actor_id=context.user.id if context.user else None,
                action=action,
                resource_type="data_table",
                resource_id=resource_id,
                metadata=metadata or {},
            )
            await session.commit()
    except Exception:
        logger.exception("Failed to append data table audit: action=%s resource=%s", action, resource_id)


def _parse_json_query(value: str | None, label: str) -> dict:
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail=f"{label} 必须是合法 JSON")
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail=f"{label} 必须是对象")
    return parsed


@router.get("", response_model=TableListResponse, dependencies=[Depends(require_workspace_capability("table.read"))])
async def list_tables(
    search: str = Query(""),
    include_archived: bool = Query(False),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        tables, total = await service.list_tables(
            context.workspace_id,
            search=search,
            include_archived=include_archived,
            offset=offset,
            limit=limit,
        )
        return TableListResponse(tables=[table_to_response(item) for item in tables], totalCount=total)


@router.post(
    "",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def create_table(body: CreateTableRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        table = await service.create_table(
            context.workspace_id,
            name=body.name,
            description=body.description,
            schema=body.definition,
            metadata=body.metadata.model_dump(by_alias=True) if body.metadata else None,
            initial_row_count=body.initialRowCount,
            created_by=context.user.id if context.user else None,
            resource_scope=body.resourceScope,
        )
        response = table_to_response(table)
        audit_metadata = {"name": table.name}
        await session.commit()
        await _audit(context, action="data_table.created", resource_id=table.id, metadata=audit_metadata)
        return response


@router.post(
    "/import-csv",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.import")), Depends(require_csrf_token)],
)
async def import_csv(file: UploadFile = File(...), context: WorkspaceContext = Depends(current_workspace_context)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    content = (await file.read()).decode("utf-8-sig", errors="replace")
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        table = await service.import_csv(
            context.workspace_id,
            file_name=file.filename,
            content=content,
            created_by=context.user.id if context.user else None,
        )
        response = table_to_response(table)
        audit_metadata = {"fileName": file.filename}
        await session.commit()
        await _audit(context, action="data_table.imported", resource_id=table.id, metadata=audit_metadata)
        return response


@router.post(
    "/{table_id}/import-csv",
    dependencies=[Depends(require_workspace_capability("table.import")), Depends(require_csrf_token)],
)
async def import_csv_into_table(
    table_id: str,
    file: UploadFile = File(...),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    content = (await file.read()).decode("utf-8-sig", errors="replace")
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        table, inserted_count = await service.import_csv_into_table(
            table_id,
            context.workspace_id,
            content=content,
        )
        response = {"table": table_to_response(table), "insertedCount": inserted_count}
        audit_metadata = {"fileName": file.filename, "insertedCount": inserted_count}
        await session.commit()
        await _audit(context, action="data_table.csv_appended", resource_id=table.id, metadata=audit_metadata)
        return response


@router.get("/{table_id}", response_model=DataTableResponse, dependencies=[Depends(require_workspace_capability("table.read"))])
async def get_table(table_id: str, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        table = await DataTableService(session).require_table(table_id, context.workspace_id)
        return table_to_response(table)


@router.patch(
    "/{table_id}",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def update_table(table_id: str, body: UpdateTableRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        table = await service.update_table(
            table_id,
            context.workspace_id,
            name=body.name,
            description=body.description,
            metadata=body.metadata.model_dump(by_alias=True) if body.metadata else None,
        )
        response = table_to_response(table)
        audit_metadata = {"name": table.name}
        await session.commit()
        await _audit(context, action="data_table.updated", resource_id=table.id, metadata=audit_metadata)
        return response


@router.delete(
    "/{table_id}",
    dependencies=[Depends(require_workspace_capability("table.delete")), Depends(require_csrf_token)],
)
async def delete_table(table_id: str, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        await DataTableService(session).archive_table(table_id, context.workspace_id)
        await session.commit()
        await _audit(context, action="data_table.deleted", resource_id=table_id)
        return {"ok": True}


@router.post(
    "/{table_id}/columns",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def add_column(table_id: str, body: AddColumnRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        table = await DataTableService(session).add_column(table_id, context.workspace_id, body)
        response = table_to_response(table)
        await session.commit()
        return response


@router.patch(
    "/{table_id}/columns",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def update_column(table_id: str, body: UpdateColumnRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        table = await DataTableService(session).update_column(table_id, context.workspace_id, body.columnId, body.updates)
        response = table_to_response(table)
        await session.commit()
        return response


@router.delete(
    "/{table_id}/columns",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def delete_column(table_id: str, body: DeleteColumnRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        table = await DataTableService(session).delete_column(table_id, context.workspace_id, body.columnId)
        response = table_to_response(table)
        await session.commit()
        return response


@router.post(
    "/{table_id}/columns/delete",
    response_model=DataTableResponse,
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def delete_column_post(table_id: str, body: DeleteColumnRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        table = await DataTableService(session).delete_column(table_id, context.workspace_id, body.columnId)
        response = table_to_response(table)
        await session.commit()
        return response


@router.get("/{table_id}/rows", response_model=RowQueryResponse, dependencies=[Depends(require_workspace_capability("table.read"))])
async def list_rows(
    table_id: str,
    filter: str | None = Query(None),  # noqa: A002 - API query name mirrors Sim
    sort: str | None = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    include_total: bool = Query(True),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        rows, total = await service.query_rows(
            table_id,
            context.workspace_id,
            filter_=_parse_json_query(filter, "filter"),
            sort=_parse_json_query(sort, "sort"),
            offset=offset,
            limit=limit,
            include_total=include_total,
        )
        return RowQueryResponse(
            rows=[row_to_response(row) for row in rows],
            rowCount=len(rows),
            totalCount=total,
            limit=limit,
            offset=offset,
        )


@router.post("/{table_id}/rows/query", response_model=RowQueryResponse, dependencies=[Depends(require_workspace_capability("table.read"))])
async def query_rows(table_id: str, body: QueryRowsRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        rows, total = await service.query_rows(
            table_id,
            context.workspace_id,
            filter_=body.filter,
            sort=body.sort,
            offset=body.offset,
            limit=body.limit,
            include_total=body.includeTotal,
        )
        return RowQueryResponse(rows=[row_to_response(row) for row in rows], rowCount=len(rows), totalCount=total, limit=body.limit, offset=body.offset)


@router.post(
    "/{table_id}/rows",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def insert_row(table_id: str, body: InsertRowRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        row = await DataTableService(session).insert_row(
            table_id,
            context.workspace_id,
            body.data,
            position=body.position,
            allow_draft=body.allowDraft,
        )
        response = {"row": row_to_response(row)}
        await session.commit()
        return response


@router.post(
    "/{table_id}/rows/batch",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def batch_insert_rows(table_id: str, body: BatchInsertRowsRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        rows = await DataTableService(session).batch_insert_rows(table_id, context.workspace_id, body.rows)
        response = {"rows": [row_to_response(row) for row in rows], "insertedCount": len(rows)}
        await session.commit()
        return response


@router.post(
    "/{table_id}/rows/upsert",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def upsert_row(table_id: str, body: UpsertRowRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        row, operation = await DataTableService(session).upsert_row(
            table_id,
            context.workspace_id,
            body.data,
            conflict_target=body.conflictTarget,
        )
        response = {"row": row_to_response(row), "operation": operation}
        await session.commit()
        return response


@router.patch(
    "/{table_id}/rows/{row_id}",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def update_row(table_id: str, row_id: str, body: UpdateRowRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        row = await DataTableService(session).update_row(table_id, row_id, context.workspace_id, body.data)
        response = {"row": row_to_response(row)}
        await session.commit()
        return response


@router.patch(
    "/{table_id}/rows",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def batch_update_rows(table_id: str, body: BatchUpdateRowsRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        updated_ids: list[str] = []
        for item in body.updates:
            row_id = str(item.get("rowId") or item.get("id") or "")
            if not row_id:
                continue
            row = await service.update_row(table_id, row_id, context.workspace_id, item.get("data") or {})
            updated_ids.append(row.id)
        await session.commit()
        return {"updatedCount": len(updated_ids), "updatedRowIds": updated_ids}


@router.post(
    "/{table_id}/rows/update-by-filter",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def update_rows_by_filter(table_id: str, body: BulkRowsRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        count, ids = await DataTableService(session).update_rows_by_filter(
            table_id,
            context.workspace_id,
            body.filter,
            body.data or {},
            limit=body.limit,
        )
        await session.commit()
        return {"updatedCount": count, "updatedRowIds": ids}


@router.delete(
    "/{table_id}/rows/{row_id}",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def delete_row(table_id: str, row_id: str, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        deleted = await DataTableService(session).delete_row(table_id, row_id, context.workspace_id)
        await session.commit()
        return {"deletedCount": 1 if deleted else 0}


@router.post(
    "/{table_id}/rows/delete-by-filter",
    dependencies=[Depends(require_workspace_capability("table.write")), Depends(require_csrf_token)],
)
async def delete_rows_by_filter(table_id: str, body: BulkRowsRequest, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        count, ids = await DataTableService(session).delete_rows_by_filter(
            table_id,
            context.workspace_id,
            body.filter,
            row_ids=body.rowIds,
            limit=body.limit,
        )
        await session.commit()
        return {"deletedCount": count, "deletedRowIds": ids}


@router.get("/{table_id}/export.csv", dependencies=[Depends(require_workspace_capability("table.export"))])
async def export_csv(table_id: str, context: WorkspaceContext = Depends(current_workspace_context)):
    async with session_factory.create_session() as session:
        service = DataTableService(session)
        table = await service.require_table(table_id, context.workspace_id)
        csv_text = await service.export_csv(table_id, context.workspace_id)
        filename = quote(f"{table.name}.csv")
        return Response(
            content=csv_text.encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )
