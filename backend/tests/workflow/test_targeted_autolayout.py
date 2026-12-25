from __future__ import annotations

from unittest.mock import patch

from app.core.workflow.autolayout import apply_targeted_autolayout, get_targeted_layout_impact


def _node(node_id: str, x: float, y: float) -> dict:
    return {"id": node_id, "type": "llm", "position": {"x": x, "y": y}, "data": {}}


def _edge(source: str, target: str) -> dict:
    return {"id": f"{source}-{target}", "source": source, "target": target}


def test_targeted_layout_impact_tracks_added_nodes_and_changed_edge_sources() -> None:
    before = {
        "nodes": [_node("start", 50, 50), _node("middle", 150, 50), _node("end", 250, 50)],
        "edges": [_edge("start", "middle"), _edge("middle", "end")],
    }
    after = {
        "nodes": [*before["nodes"], _node("new", 120, 120)],
        "edges": [_edge("start", "middle"), _edge("middle", "new"), _edge("new", "end")],
    }

    impact = get_targeted_layout_impact(before, after)

    assert impact["layoutNodeIds"] == ["new"]
    assert impact["shiftSourceNodeIds"] == ["middle", "new"]


def test_targeted_layout_keeps_unaffected_upstream_anchor_stable() -> None:
    before = {
        "nodes": [_node("start", 50, 50), _node("middle", 150, 50), _node("end", 250, 50)],
        "edges": [_edge("start", "middle"), _edge("middle", "end")],
    }
    after = {
        "nodes": [*before["nodes"], _node("new", 120, 120)],
        "edges": [_edge("start", "middle"), _edge("middle", "new"), _edge("new", "end")],
    }
    calculated = {
        "start": {"x": 0, "y": 0},
        "middle": {"x": 100, "y": 0},
        "new": {"x": 200, "y": 0},
        "end": {"x": 300, "y": 0},
    }

    with patch("app.core.workflow.autolayout._run_elk_layout", return_value=calculated):
        result = apply_targeted_autolayout(before, after)

    positions = {node["id"]: node["position"] for node in result["nodes"]}
    assert positions["start"] == {"x": 50, "y": 50}
    assert positions["middle"] == {"x": 150.0, "y": 50.0}
    assert positions["new"] == {"x": 250.0, "y": 50.0}
    assert positions["end"] == {"x": 350.0, "y": 50.0}


def test_edit_engine_builds_edges_only_from_params_connections() -> None:
    from app.core.agent.tools.edit_workflow.engine import _apply_operations
    from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation

    workflow = {
        "id": "wf_test",
        "name": "test",
        "nodes": [
            {"id": "start", "type": "start", "title": "开始", "config": {}, "position": {"x": 0, "y": 0}, "data": {}},
            {"id": "end", "type": "end", "title": "结束", "config": {}, "position": {"x": 300, "y": 0}, "data": {}},
        ],
        "edges": [_edge("start", "end")],
    }
    operations = [
        EditWorkflowOperation(operation_type="edit", block_id="start", params={"connections": {"source": ["middle"]}}),
        EditWorkflowOperation(
            operation_type="add",
            block_id="middle",
            params={
                "type": "llm",
                "name": "处理中",
                "config": {"systemPrompt": "处理输入"},
                "connections": {"source": ["end"]},
            },
        ),
    ]

    with patch(
        "app.core.agent.tools.edit_workflow.engine.apply_targeted_autolayout",
        side_effect=lambda _before, after: after,
    ):
        result = _apply_operations(workflow, operations)

    edge_pairs = {(edge["source"], edge["target"]) for edge in result["workflow"]["edges"]}
    assert edge_pairs == {("start", "middle"), ("middle", "end")}
    assert not result["workflow"]["nodes"][0].get("data", {}).get("pendingConnections")
