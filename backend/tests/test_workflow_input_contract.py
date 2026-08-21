from app.core.nodes.utils import canonicalize_start_variables, start_variable_key
from app.schemas.workflow import WorkflowRunRequest


def test_start_variable_key_accepts_canonical_and_legacy_aliases():
    assert start_variable_key({"key": "query", "id": "legacy"}) == "query"
    assert start_variable_key({"id": "query"}) == "query"
    assert start_variable_key({"name": "query"}) == "query"
    assert start_variable_key({"variable": "query"}) == "query"


def test_canonicalize_start_variables_makes_generated_and_manual_shapes_equal():
    manual = {
        "nodes": [{
            "id": "start",
            "type": "start",
            "config": {"variables": [{
                "id": "query",
                "label": "问题",
                "type": "text",
                "required": True,
                "defaultValue": "你好",
                "options": ["a", "b"],
            }]},
        }]
    }
    generated = {
        "nodes": [{
            "id": "start",
            "type": "start",
            "config": {"variables": [{
                "name": "query",
                "label": "问题",
                "type": "string",
                "required": True,
                "default": "你好",
                "options": [
                    {"label": "a", "value": "a"},
                    {"label": "b", "value": "b"},
                ],
            }]},
        }]
    }

    assert canonicalize_start_variables(manual) == canonicalize_start_variables(generated)
    field = manual["nodes"][0]["config"]["variables"][0]
    assert field == {
        "key": "query",
        "label": "问题",
        "type": "string",
        "required": True,
        "default": "你好",
        "options": [
            {"label": "a", "value": "a"},
            {"label": "b", "value": "b"},
        ],
    }


def test_workflow_run_request_prefers_structured_inputs_contract():
    request = WorkflowRunRequest.model_validate({
        "workflowId": "wf-1",
        "inputs": {"query": "包含；和=的原始内容", "limit": 3, "enabled": False},
    })

    assert request.input == ""
    assert request.inputs == {"query": "包含；和=的原始内容", "limit": 3, "enabled": False}


def test_workflow_run_request_keeps_legacy_input_during_migration():
    request = WorkflowRunRequest.model_validate({"workflowId": "wf-1", "input": "query=legacy"})

    assert request.input == "query=legacy"
    assert request.inputs == {}


def test_canonicalize_start_variables_rejects_duplicate_or_invalid_keys():
    duplicate = {"nodes": [{"type": "start", "config": {"variables": [
        {"id": "query"}, {"name": "query"},
    ]}}]}
    invalid = {"nodes": [{"type": "start", "config": {"variables": [{"id": "bad key"}]}}]}

    try:
        canonicalize_start_variables(duplicate)
    except ValueError as error:
        assert "重复" in str(error)
    else:
        raise AssertionError("duplicate input keys must be rejected")

    try:
        canonicalize_start_variables(invalid)
    except ValueError as error:
        assert "不合法" in str(error)
    else:
        raise AssertionError("invalid input keys must be rejected")
