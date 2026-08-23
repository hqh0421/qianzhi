from app.services.resource_impact_service import _contains, _impact


def test_contains_matches_exact_nested_resource_ids_only():
    payload = {"nodes": [{"data": {"fileId": "file_demo"}}]}
    assert _contains(payload, {"file_demo"}) is True
    assert _contains(payload, {"file"}) is False


def test_impact_hash_is_deterministic_and_order_independent():
    first = {"type": "workflow", "id": "wf_2", "name": "B", "field": "nodes"}
    second = {"type": "knowledge_document", "id": "doc_1", "name": "A", "field": "fileId"}
    left = _impact("file", "file_demo", [first, second])
    right = _impact("file", "file_demo", [second, first])

    assert left == right
    assert left["count"] == 2
    assert len(left["impactHash"]) == 64
