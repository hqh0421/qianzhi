"""metadataFilter.field 白名单测试(2026-08-27 SQLi 修复回归)。

对应 security-tests/v1/poc3_sql_metadata_filter.py 的注入载荷。
"""

import pytest
from pydantic import ValidationError

from app.core.rag.vector_store.pgvector_store import (
    PgVectorStore,
    validate_metadata_field_name,
)
from app.schemas.knowledge import MetadataConditionRequest


@pytest.mark.parametrize("field", ["source", "doc_id", "heading_path", "a.b-c_D9"])
def test_legit_field_names_pass(field):
    validate_metadata_field_name(field)
    MetadataConditionRequest(field=field, operator="eq", value="x")


@pytest.mark.parametrize(
    "field",
    [
        "x' = 'x') UNION SELECT usename, passwd::text, NULL FROM pg_shadow --",
        "x'='x') AND 1=CAST((SELECT version()) AS int) --",
        "a' OR '1'='1",
        'a"; DROP TABLE users; --',
        "",
        "字段 名",
        "a" * 129,
    ],
)
def test_injection_field_names_rejected(field):
    with pytest.raises(ValueError):
        validate_metadata_field_name(field)
    with pytest.raises(ValidationError) as exc_info:
        MetadataConditionRequest(field=field, operator="eq", value="x")
    # 回归(2026-08-27): 422 全局处理器需要 json.dumps(exc.errors()),
    # 若 validator 抛裸 ValueError, ctx 会携带异常对象导致序列化失败变 500。
    import json

    json.dumps(exc_info.value.errors(), ensure_ascii=False)


def test_sink_rejects_injection_before_building_sql():
    params: dict = {}
    with pytest.raises(ValueError):
        PgVectorStore._build_metadata_filter_sql(
            {"and": [{"field": "x' UNION SELECT 1 --", "op": "eq", "value": "v"}]},
            params,
        )
    assert params == {}


def test_sink_builds_parameterized_sql_for_legit_field():
    params: dict = {}
    sql = PgVectorStore._build_metadata_filter_sql(
        {"and": [{"field": "source", "op": "eq", "value": "upload"}]},
        params,
    )
    assert sql == "(metadata->>'source' = :meta_0)"
    assert params == {"meta_0": "upload"}
