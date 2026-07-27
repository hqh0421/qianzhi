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
