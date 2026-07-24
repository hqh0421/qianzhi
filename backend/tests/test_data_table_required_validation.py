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
