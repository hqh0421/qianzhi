from typing import Any

import pytest

from app.core.agent.tools import web_search


class _FakeResponse:
    status_code = 200

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def json(self) -> dict[str, Any]:
        return self._payload


class _FakeAsyncClient:
    def __init__(self, response: _FakeResponse, **_: Any) -> None:
        self._response = response

    async def __aenter__(self) -> "_FakeAsyncClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def get(self, *_: Any, **__: Any) -> _FakeResponse:
        return self._response


def _mock_searxng(monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any]) -> None:
    response = _FakeResponse(payload)
    monkeypatch.setattr(
        web_search.httpx,
        "AsyncClient",
        lambda **kwargs: _FakeAsyncClient(response, **kwargs),
    )


@pytest.mark.asyncio
async def test_web_search_reports_engine_outage_instead_of_successful_empty_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_searxng(
        monkeypatch,
        {
            "results": [],
            "unresponsive_engines": [
                ["baidu", "HTTP connection error"],
                ["bing", "HTTP connection error"],
                ["baidu", "HTTP connection error"],
            ],
        },
    )

    result = await web_search._web_search({"query": "今日行情"}, None)

    assert result.ok is False
    assert "搜索引擎连接失败" in result.summary
    assert result.data is not None
    assert result.data["unresponsiveEngines"] == [
        {"engine": "baidu", "reason": "HTTP connection error"},
        {"engine": "bing", "reason": "HTTP connection error"},
    ]
    assert result.errors == [result.summary]


@pytest.mark.asyncio
async def test_web_search_keeps_genuine_empty_result_successful(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_searxng(monkeypatch, {"results": [], "unresponsive_engines": []})

    result = await web_search._web_search({"query": "非常冷门的查询"}, None)

    assert result.ok is True
    assert result.data is not None
    assert result.data["results"] == []
    assert result.data["unresponsiveEngines"] == []


@pytest.mark.asyncio
async def test_web_search_preserves_results_and_reports_partial_engine_outage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_searxng(
        monkeypatch,
        {
            "results": [
                {
                    "title": "测试结果",
                    "url": "https://example.com/result",
                    "content": "与测试查询相关的正文",
                    "engine": "wikipedia",
                }
            ],
            "unresponsive_engines": [["bing", "timeout"]],
        },
    )

    result = await web_search._web_search({"query": "测试查询", "max_results": 5}, None)

    assert result.ok is True
    assert result.data is not None
    assert result.data["returnedResults"] == 1
    assert result.data["unresponsiveEngines"] == [{"engine": "bing", "reason": "timeout"}]
    assert "另有 1 个搜索引擎不可用" in result.summary
