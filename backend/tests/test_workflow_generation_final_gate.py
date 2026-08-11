from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from app.api.v1 import workflow_generate_stream
from app.core.agent.subagent import _auto_validate_workflow
from app.core.agent.tools.edit_workflow.helpers import _edge_id
from app.core.workflow.edges import deduplicate_workflow_edges
from app.core.workflow.guardrails import validate_workflow_for_persistence
from app.core.workflow.lint import lint_workflow


def _node(node_id: str, node_type: str) -> dict:
    return {
        "id": node_id,
        "type": node_type,
        "title": node_id,
        "config": {},
        "position": {"x": 0, "y": 0},
        "enabled": True,
        "outputs": {},
        "data": {},
    }


def _edge(
    edge_id: str,
    source: str,
    target: str,
    *,
    source_handle: str = "source",
    target_handle: str = "target",
) -> dict:
    return {
        "id": edge_id,
        "source": source,
        "sourceHandle": source_handle,
        "target": target,
        "targetHandle": target_handle,
    }


def _preview_tool_call(workflow: dict) -> list[dict]:
    return [{
        "name": "edit_workflow",
        "result": {"data": {"workflowPreview": workflow}},
    }]


def test_exact_semantic_duplicate_edges_are_deduplicated():
    first = _edge("e1", "start", "end")
    duplicate = _edge("e2", "start", "end")
    workflow = {"id": "wf_duplicate", "edges": [first, duplicate]}

    removed = deduplicate_workflow_edges(workflow)

    assert [edge["id"] for edge in removed] == ["e2"]
    assert workflow["edges"] == [first]


def test_deduplication_preserves_distinct_branch_handles():
    workflow = {
        "id": "wf_branch_edges",
        "edges": [
            _edge("e1", "condition", "end", source_handle="true"),
            _edge("e2", "condition", "end", source_handle="false"),
        ],
    }

    removed = deduplicate_workflow_edges(workflow)

    assert removed == []
    assert len(workflow["edges"]) == 2


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            {"id": "e1", "source": "start", "target": "end"},
            _edge("e2", "start", "end"),
        ),
        (
            _edge("e1", "start", "end", source_handle="success"),
            _edge("e2", "start", "end", source_handle="source"),
        ),
    ],
)
def test_deduplication_normalizes_sim_default_handle_aliases(first: dict, second: dict):
    workflow = {"id": "wf_aliases", "edges": [first, second]}

    removed = deduplicate_workflow_edges(workflow)

    assert [edge["id"] for edge in removed] == ["e2"]
    assert workflow["edges"] == [first]


def test_target_handle_participates_in_generated_edge_id():
    first = _edge_id("wf_test", "source", "target", "branch", "input_a")
    second = _edge_id("wf_test", "source", "target", "branch", "input_b")

    assert first != second


def test_lint_allows_alternate_path_on_a_different_source_branch():
    workflow = {
        "id": "wf_distinct_branches",
        "nodes": [
            _node("start", "start"),
            _node("condition", "condition"),
            _node("llm_1", "llm"),
            _node("end", "end"),
        ],
        "edges": [
            _edge("e1", "start", "condition"),
            _edge("e2", "condition", "end", source_handle="true"),
            _edge("e3", "condition", "llm_1", source_handle="false"),
            _edge("e4", "llm_1", "end"),
        ],
    }

    lint = lint_workflow(workflow)

    assert lint["hasIssues"] is False
    assert lint["redundantEdges"] == []


@pytest.mark.asyncio
async def test_auto_validate_reports_real_redundant_edge_to_parent_agent():
    workflow = {
        "id": "wf_redundant",
        "nodes": [
            _node("start", "start"),
            _node("llm_1", "llm"),
            _node("llm_2", "llm"),
            _node("end", "end"),
        ],
        "edges": [
            _edge("e1", "start", "llm_1"),
            _edge("e2", "llm_1", "llm_2"),
            _edge("e3", "llm_2", "end"),
            _edge("e4", "start", "llm_2"),
        ],
    }

    result = await _auto_validate_workflow(
        workflow["id"],
        None,
        dry_run=True,
        tool_calls=_preview_tool_call(workflow),
    )

    assert result is not None
    assert result["ok"] is False
    assert any("redundantEdges" in issue for issue in result["issues"])


def test_final_gate_allows_distinct_condition_branches_to_converge():
    condition = _node("condition", "condition")
    condition["config"] = {
        "ifElseConfig": {
            "_targetBranches": [
                {"id": "true", "name": "IF"},
                {"id": "false", "name": "ELSE"},
            ],
            "cases": [
                {
                    "case_id": "true",
                    "logical_operator": "and",
                    "conditions": [],
                },
            ],
        },
    }
    workflow = {
        "id": "wf_branch_convergence",
        "nodes": [
            _node("start", "start"),
            condition,
            _node("end", "end"),
        ],
        "edges": [
            _edge("e1", "start", "condition"),
            _edge("e2", "condition", "end", source_handle="true"),
            _edge("e3", "condition", "end", source_handle="false"),
        ],
    }

    report = validate_workflow_for_persistence(workflow)

    assert report["lint"]["hasIssues"] is False


@pytest.mark.asyncio
async def test_failed_new_generation_discards_committed_blank_workflow(monkeypatch):
    cleanup_session = type(
        "CleanupSession",
        (),
        {"commit": AsyncMock(), "rollback": AsyncMock()},
    )()
    delete_workflow = AsyncMock(return_value=True)
    close_session = AsyncMock()
    monkeypatch.setattr(
        workflow_generate_stream.session_factory,
        "create_session",
        lambda: cleanup_session,
    )
    monkeypatch.setattr(
        workflow_generate_stream.workflow_service,
        "delete_workflow_db",
        delete_workflow,
    )
    monkeypatch.setattr(workflow_generate_stream, "close_session_safely", close_session)

    await workflow_generate_stream._discard_new_generation_workflow("wf_new", "workspace_1")

    delete_workflow.assert_awaited_once_with(
        cleanup_session,
        "wf_new",
        tenant_id="workspace_1",
    )
    cleanup_session.commit.assert_awaited_once()
    cleanup_session.rollback.assert_not_awaited()
    close_session.assert_awaited_once_with(cleanup_session)


@pytest.mark.asyncio
async def test_generation_cleanup_failure_does_not_replace_original_error(monkeypatch):
    cleanup_session = type(
        "CleanupSession",
        (),
        {"commit": AsyncMock(), "rollback": AsyncMock()},
    )()
    monkeypatch.setattr(
        workflow_generate_stream.session_factory,
        "create_session",
        lambda: cleanup_session,
    )
    monkeypatch.setattr(
        workflow_generate_stream.workflow_service,
        "delete_workflow_db",
        AsyncMock(side_effect=RuntimeError("cleanup unavailable")),
    )
    close_session = AsyncMock()
    monkeypatch.setattr(workflow_generate_stream, "close_session_safely", close_session)

    await workflow_generate_stream._discard_new_generation_workflow("wf_new", "workspace_1")

    cleanup_session.commit.assert_not_awaited()
    cleanup_session.rollback.assert_awaited_once()
    close_session.assert_awaited_once_with(cleanup_session)
