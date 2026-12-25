from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.core.agent.tools.edit_workflow.builders import _normalize_block_ids
from app.core.agent.tools.edit_workflow.executor import _edit_workflow_executor
from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
from app.core.workflow.guardrails import validate_workflow_for_persistence
from app.services.copilot_service import _extract_workflow_preview


def _base_workflow() -> dict:
    return {
        "id": "wf_preview_test",
        "name": "预览累积测试",
        "nodes": [
            {
                "id": "start",
                "type": "start",
                "title": "开始",
                "config": {"variables": [{"id": "query", "type": "paragraph", "label": "输入"}]},
                "position": {"x": 0, "y": 0},
                "enabled": True,
                "data": {},
            },
            {
                "id": "end",
                "type": "end",
                "title": "结束",
                "config": {},
                "position": {"x": 400, "y": 0},
                "enabled": True,
                "data": {},
            },
        ],
        "edges": [],
    }


@pytest.mark.asyncio
async def test_dry_run_edits_accumulate_on_request_scoped_preview() -> None:
    loader = AsyncMock(return_value=_base_workflow())
    def no_layout(_before, after):
        return after

    with (
        patch("app.core.agent.tools.edit_workflow.executor._load_workflow", loader),
        patch("app.core.agent.tools.edit_workflow.engine.apply_targeted_autolayout", side_effect=no_layout),
    ):
        first = await _edit_workflow_executor(
            {
                "workflow_id": "wf_preview_test",
                "dry_run": True,
                "operations": [
                    {
                        "operation_type": "add",
                        "block_id": "translate_node",
                        "params": {
                            "type": "llm",
                            "name": "翻译",
                            "config": {"systemPrompt": "翻译：{start.query}"},
                        },
                    }
                ],
            },
            session=None,
        )

        assert first.ok
        assert first.data["dagValidationErrors"]
        first_preview = first.data["workflowPreview"]
        internal_id = first.data["idMapping"]["translate_node"]

        second = await _edit_workflow_executor(
            {
                "workflow_id": "wf_preview_test",
                "dry_run": True,
                "current_workflow": first_preview,
                "block_id_mapping": first.data["idMapping"],
                "operations": [
                    {
                        "operation_type": "edit",
                        "block_id": "start",
                        "params": {"connections": {"source": ["translate_node"]}},
                    },
                    {
                        "operation_type": "edit",
                        "block_id": "translate_node",
                        "params": {
                            "name": "英语翻译",
                            "connections": {"source": ["end"]},
                        },
                    },
                ],
            },
            session=None,
        )

    assert second.ok
    assert "dagValidationErrors" not in second.data
    assert loader.await_count == 1
    final_preview = second.data["workflowPreview"]
    assert len(final_preview["nodes"]) == 3
    assert {(edge["source"], edge["target"]) for edge in final_preview["edges"]} == {
        ("start", internal_id),
        (internal_id, "end"),
    }
    translated = next(node for node in final_preview["nodes"] if node["id"] == internal_id)
    assert translated["title"] == "英语翻译"
    validate_workflow_for_persistence(final_preview, reject_lint=False)


def test_block_alias_mapping_is_idempotent_and_updates_prompt_references() -> None:
    workflow_id = "wf_mapping_test"
    first_ops = [
        EditWorkflowOperation(
            operation_type="add",
            block_id="translate_node",
            params={
                "type": "llm",
                "name": "翻译",
                "config": {"systemPrompt": "输入：{start.query}"},
            },
        ),
        EditWorkflowOperation(
            operation_type="add",
            block_id="polish_node",
            params={
                "type": "llm",
                "name": "润色",
                "config": {"systemPrompt": "润色：{{translate_node.output}}"},
            },
        ),
    ]
    normalized, mapping = _normalize_block_ids(first_ops, workflow_id)

    retry_ops = [
        EditWorkflowOperation(
            operation_type="edit",
            block_id="translate_node",
            params={"connections": {"source": ["polish_node"]}},
        )
    ]
    normalized_retry, retry_mapping = _normalize_block_ids(retry_ops, workflow_id)

    assert retry_mapping["translate_node"] == mapping["translate_node"]
    assert normalized_retry[0].block_id == mapping["translate_node"]
    prompt = normalized[1].params["config"]["systemPrompt"]
    assert prompt == f"润色：{{{{{mapping['translate_node']}.output}}}}"


def test_extract_workflow_preview_returns_newest_nested_snapshot() -> None:
    old = {"id": "wf", "nodes": [{"id": "old"}], "edges": []}
    new = {"id": "wf", "nodes": [{"id": "new"}], "edges": []}
    tool_calls = [
        {
            "name": "workflow",
            "result": {
                "data": {
                    "toolCalls": [
                        {"name": "edit_workflow", "result": {"data": {"workflowPreview": old}}},
                        {"name": "edit_workflow", "result": {"data": {"workflowPreview": new}}},
                    ]
                }
            },
        }
    ]

    assert _extract_workflow_preview(tool_calls) == new
