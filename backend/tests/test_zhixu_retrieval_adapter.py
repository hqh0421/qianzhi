"""知序检索适配器（替换内置 RAG 检索腿）的契约回归。

固化三条红线：
1. workspace_id 只用于选 Key，绝不进请求体；
2. 无调用者上下文时不传 principal，让知序走保守模式，绝不放宽成全租户；
3. 知序 ERROR envelope / HTTP 非 2xx 必须显式失败，不静默回退本地 RAG。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.api.v1 import identity
from app.core.rag.entities.retrieval_config import RetrievalConfig
from app.core.rag.retrieval import zhixu_adapter
from app.core.rag.retrieval.zhixu_adapter import ZhiXuRetrievalAdapter, ZhiXuRetrievalError


def _cfg(**overrides):
    base = dict(
        zhixu_enabled=True,
        zhixu_core_url="http://core:8000",
        zhixu_api_key="fallback-key",
        zhixu_tenant_key_map="qz_w1:key-w1",
        zhixu_query_path="/v1/knowledge/query",
        zhixu_top_k=20,
        zhixu_timeout_seconds=5.0,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _payload(error=None):
    if error:
        return {"data": None, "error": {"code": "store", "message": str(error)}}
    return {
        "data": {
            "tenant": "qz_w1",
            "mode": "engine",
            "results": [
                {
                    "chunk_id": "ch1",
                    "episode_id": "ep1",
                    "score": 0.82,
                    "content": "保修期 24 个月",
                    "pages": [3],
                    "paragraphs": [2],
                    "boxes": [],
                    "title": "UPS 保修政策.pdf",
                    "dataset": "default",
                    "doc_category": "policy",
                    "cert_id": "",
                    "valid_from": "2026-01-01",
                    "valid_to": "",
                    "anchor": {
                        "filename": "UPS 保修政策.pdf",
                        "object_key": "w1/kb1/a.pdf",
                        "source_uri": "minio://qianzhi/w1/kb1/a.pdf",
                    },
                }
            ],
        },
        "error": None,
    }


@pytest.fixture()
def fake_http(monkeypatch):
    calls: list[dict] = []
    state = {"payload": _payload()}

    class FakeResponse:
        status_code = 200

        def json(self):
            return state["payload"]

    class FakeClient:
        def __init__(self, **kwargs):
            calls.append({"client_kwargs": kwargs})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            calls.append({"url": url, "body": json, "headers": headers})
            return FakeResponse()

    monkeypatch.setattr(zhixu_adapter.httpx, "AsyncClient", FakeClient)
    return calls, state


@pytest.mark.asyncio
async def test_request_uses_key_for_tenant_and_sends_principal(fake_http, monkeypatch):
    calls, _ = fake_http
    monkeypatch.setattr(
        identity, "_actor_context",
        SimpleNamespace(get=lambda: identity.ActorContext("U1", "ADMIN")),
    )

    docs = await ZhiXuRetrievalAdapter(workspace_id="w1", kb_id="kb1", cfg=_cfg()).retrieve(
        "保修期多久", RetrievalConfig(top_k=3)
    )

    req = next(c for c in calls if "body" in c)
    assert req["url"] == "http://core:8000/v1/knowledge/query"
    assert req["body"] == {
        "query": "保修期多久",
        "top_k": 3,
        "principal": {"labels": ["owner:u1", "role:admin"]},
    }
    assert "tenant" not in req["body"]
    assert req["headers"]["X-API-Key"] == "key-w1"
    assert req["headers"]["X-Actor"] == "U1"

    assert len(docs) == 1
    doc = docs[0]
    assert doc.page_content == "保修期 24 个月"
    assert doc.metadata["segment_id"] == "ch1"
    assert doc.metadata["document_name"] == "UPS 保修政策.pdf"
    assert doc.metadata["page_number"] == 3
    assert doc.metadata["position"] == "2"
    assert doc.metadata["document_id"] == "w1/kb1/a.pdf"
    assert doc.metadata["source_uri"] == "minio://qianzhi/w1/kb1/a.pdf"
    assert doc.metadata["zhixu"] is True


@pytest.mark.asyncio
async def test_no_actor_omits_principal_and_actor_header(fake_http, monkeypatch):
    calls, _ = fake_http
    monkeypatch.setattr(identity, "_actor_context", SimpleNamespace(get=lambda: None))

    await ZhiXuRetrievalAdapter(workspace_id="w1", kb_id="kb1", cfg=_cfg()).retrieve(
        "保修期多久", RetrievalConfig()
    )

    req = next(c for c in calls if "body" in c)
    assert "principal" not in req["body"]
    assert "X-Actor" not in req["headers"]


@pytest.mark.asyncio
async def test_business_error_is_not_swallowed(fake_http):
    _, state = fake_http
    state["payload"] = _payload("Qdrant 不可用")

    with pytest.raises(ZhiXuRetrievalError, match="Qdrant 不可用"):
        await ZhiXuRetrievalAdapter(workspace_id="w1", kb_id="kb1", cfg=_cfg()).retrieve(
            "保修期多久", RetrievalConfig()
        )


@pytest.mark.asyncio
async def test_score_threshold_filters_knowledge_results(fake_http):
    _, state = fake_http
    payload = _payload()
    payload["data"]["results"].append({**payload["data"]["results"][0], "chunk_id": "ch2", "score": 0.1})
    state["payload"] = payload

    docs = await ZhiXuRetrievalAdapter(workspace_id="w1", kb_id="kb1", cfg=_cfg()).retrieve(
        "保修期多久",
        RetrievalConfig(score_threshold_enabled=True, score_threshold=0.5),
    )
    assert [doc.metadata["segment_id"] for doc in docs] == ["ch1"]
