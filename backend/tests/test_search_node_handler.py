from __future__ import annotations

import asyncio

import pytest

from app.core.agent.tools.registry import AgentToolExecutionResult
from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers import _search as search_handler
from app.core.nodes.handlers._search import SearchNodeHandler


def _context(config: dict) -> NodeExecutionContext:
    return NodeExecutionContext(
        node={"id": "search", "type": "search", "title": "联网查询", "config": config},
        workflow={"edges": []},
        user_input="fallback query",
        step_outputs={},
        variables={},
        workspace_id="workspace",
    )


def _search_result() -> AgentToolExecutionResult:
    return AgentToolExecutionResult(
        ok=True,
        summary="found",
        data={
            "results": [
                {"title": "First", "url": "https://example.com/1", "content": "one"},
                {"title": "Second", "url": "https://example.com/2", "content": "two"},
            ],
            "quality": {"level": "high"},
            "totalResults": 2,
        },
    )


@pytest.mark.asyncio
async def test_search_only_mode_does_not_fetch_pages(monkeypatch) -> None:
    async def fake_search(payload, session):
        return _search_result()

    async def fail_fetch(payload, session):
        raise AssertionError("search_only must not fetch pages")

    monkeypatch.setattr(search_handler, "_web_search", fake_search)
    monkeypatch.setattr(search_handler, "_web_fetch", fail_fetch)

    result = await SearchNodeHandler().execute(_context({"query": "test", "fetchMode": "search_only"}))

    assert result.outputs["fetchMode"] == "search_only"
    assert result.outputs["fetchedPages"] == []
    assert all("fetch" not in item for item in result.outputs["results"])


@pytest.mark.asyncio
async def test_static_mode_fetches_in_parallel_and_links_results_by_index(monkeypatch) -> None:
    async def fake_search(payload, session):
        return _search_result()

    async def fake_fetch(payload, session):
        suffix = payload["url"].rsplit("/", 1)[-1]
        await asyncio.sleep(0.02 if suffix == "1" else 0)
        return AgentToolExecutionResult(
            ok=True,
            summary=f"page {suffix}",
            data={
                "url": payload["url"],
                "finalUrl": payload["url"],
                "title": f"Page {suffix}",
                "text": f"body {suffix}",
                "mainText": f"body {suffix}",
                "markdown": f"# Page {suffix}\nbody {suffix}",
                "metadata": {"author": "Author"},
                "sections": [{"heading": f"Page {suffix}", "text": f"body {suffix}"}],
                "extractionMethod": "trafilatura",
                "quality": {"level": "high"},
                "textChars": 6,
            },
        )

    monkeypatch.setattr(search_handler, "_web_search", fake_search)
    monkeypatch.setattr(search_handler, "_web_fetch", fake_fetch)

    result = await SearchNodeHandler().execute(
        _context({"query": "test", "fetchMode": "static", "fetchMaxResults": 2})
    )

    pages = result.outputs["fetchedPages"]
    assert [page["searchIndex"] for page in pages] == [0, 1]
    assert [page["text"] for page in pages] == ["body 1", "body 2"]
    assert result.outputs["results"][0]["fetch"] == pages[0]
    assert pages[0]["metadata"] == {"author": "Author"}


@pytest.mark.asyncio
async def test_enhanced_mode_upgrades_only_dynamic_pages(monkeypatch) -> None:
    async def fake_search(payload, session):
        return _search_result()

    async def fake_fetch(payload, session):
        dynamic = payload["url"].endswith("/1")
        return AgentToolExecutionResult(
            ok=True,
            summary="static",
            data={
                "url": payload["url"],
                "text": "loading" if dynamic else "complete",
                "requiresBrowser": dynamic,
                "quality": {"level": "low" if dynamic else "high", "requiresBrowser": dynamic},
            },
        )

    retrieve_calls = []

    async def fake_retrieve(payload, session):
        retrieve_calls.append(payload)
        return AgentToolExecutionResult(
            ok=True,
            summary="[RPA] api",
            data={
                "route": {"selectedRoute": "rpa", "outcomeCode": "public_api_discovered"},
                "result": {
                    "url": payload["url"],
                    "text": '{"price":42.89}',
                    "json": {"price": 42.89},
                    "quality": {"level": "high"},
                },
                "toolCalls": [{"name": "web_api_fetch"}],
            },
        )

    monkeypatch.setattr(search_handler, "_web_search", fake_search)
    monkeypatch.setattr(search_handler, "_web_fetch", fake_fetch)
    monkeypatch.setattr(search_handler, "_web_retrieve", fake_retrieve)

    result = await SearchNodeHandler().execute(
        _context(
            {
                "query": "test",
                "fetchMode": "enhanced",
                "fetchMaxResults": 2,
                "dynamicMaxResults": 1,
            }
        )
    )

    pages = result.outputs["fetchedPages"]
    assert len(retrieve_calls) == 1
    assert retrieve_calls[0]["allow_ai_fallback"] is False
    assert pages[0]["enhanced"] is True
    assert pages[0]["route"]["outcomeCode"] == "public_api_discovered"
    assert pages[0]["status"] == "success"
    assert pages[1]["status"] == "success"


@pytest.mark.asyncio
async def test_legacy_fetch_pages_false_maps_to_search_only(monkeypatch) -> None:
    async def fake_search(payload, session):
        return _search_result()

    monkeypatch.setattr(search_handler, "_web_search", fake_search)

    result = await SearchNodeHandler().execute(_context({"query": "test", "fetchPages": False}))

    assert result.outputs["fetchMode"] == "search_only"
