import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.data_table import DataTable
from app.services.data_table_service import DataTableService


def required_table() -> DataTable:
    return DataTable(
        workspace_id="workspace-test",
        name="Weather",
        schema={
            "columns": [
                {
                    "id": "col_weather",
                    "name": "天气",
                    "type": "text",
                    "required": True,
                    "unique": False,
                },
            ],
        },
    )


@pytest.mark.parametrize("value", [None, "", "   "])
def test_formal_row_rejects_empty_required_values(value: object) -> None:
    service = DataTableService(None)  # type: ignore[arg-type]

    with pytest.raises(HTTPException) as exc_info:
        service._normalize_row_data(required_table(), {"col_weather": value}, partial=False)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Column 天气 is required"


def test_required_value_is_normalized_when_present() -> None:
    service = DataTableService(None)  # type: ignore[arg-type]

    result = service._normalize_row_data(required_table(), {"col_weather": "晴"}, partial=False)

    assert result == {"col_weather": "晴"}


def test_draft_missing_required_column_is_detected() -> None:
    service = DataTableService(None)  # type: ignore[arg-type]

    missing = service._missing_required_columns(required_table(), {"col_weather": " "})

    assert missing == ["天气"]


def test_unique_values_use_exact_matching_not_prefix_matching() -> None:
    table = DataTable(
        workspace_id="workspace-test",
        name="Unique values",
        schema={"columns": [{"id": "col_code", "name": "code", "type": "text", "required": False, "unique": True}]},
    )
    service = DataTableService(None)  # type: ignore[arg-type]

    async def rows(*_args: object, **_kwargs: object):
        return [SimpleNamespace(id="row-12", data={"col_code": "12"})]

    service._all_rows = rows  # type: ignore[method-assign]
    asyncio.run(service._check_unique_values(table, {"col_code": "121"}))

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(service._check_unique_values(table, {"col_code": "12"}))

    assert exc_info.value.status_code == 409


def test_schema_dict_copies_nested_columns_before_editing() -> None:
    table = DataTable(
        workspace_id="workspace-test",
        name="Copy schema",
        schema={"columns": [{"id": "col_name", "name": "旧名称", "type": "text"}]},
    )
    service = DataTableService(None)  # type: ignore[arg-type]

    schema = service._schema_dict(table)
    schema["columns"][0]["name"] = "新名称"

    assert table.schema["columns"][0]["name"] == "旧名称"


def test_column_insert_metadata_uses_display_order_with_pinned_columns() -> None:
    service = DataTableService(None)  # type: ignore[arg-type]
    columns = [
        {"id": "col_a", "name": "A", "type": "text"},
        {"id": "col_b", "name": "B", "type": "text"},
        {"id": "col_c", "name": "C", "type": "text"},
    ]
    metadata = {"columnOrder": ["col_a", "col_b", "col_c"], "pinnedColumns": ["col_c"]}

    display_order = service._display_column_order(columns, metadata)
    next_metadata = service._metadata_after_column_insert(metadata, display_order, "col_new", 1)

    assert display_order == ["col_c", "col_a", "col_b"]
    assert next_metadata["columnOrder"] == ["col_c", "col_new", "col_a", "col_b"]


def test_column_delete_cleans_metadata_references() -> None:
    service = DataTableService(None)  # type: ignore[arg-type]
    metadata = {
        "columnOrder": ["col_a", "col_b", "col_c"],
        "pinnedColumns": ["col_b"],
        "columnWidths": {"col_a": 160, "col_b": 220},
    }

    next_metadata = service._metadata_after_column_delete(metadata, "col_b")

    assert next_metadata == {
        "columnOrder": ["col_a", "col_c"],
        "pinnedColumns": [],
        "columnWidths": {"col_a": 160},
    }


def test_column_rename_rewrites_legacy_metadata_keys() -> None:
    service = DataTableService(None)  # type: ignore[arg-type]
    metadata = {
        "columnOrder": ["旧列", "other"],
        "pinnedColumns": ["旧列"],
        "columnWidths": {"旧列": 180, "other": 160},
    }

    next_metadata = service._metadata_after_column_rename(metadata, "旧列", "新列")

    assert next_metadata == {
        "columnOrder": ["新列", "other"],
        "pinnedColumns": ["新列"],
        "columnWidths": {"新列": 180, "other": 160},
    }
