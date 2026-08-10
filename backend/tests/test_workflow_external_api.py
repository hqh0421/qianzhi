from pathlib import Path

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.requests import Request

from app.api.v1.workflow_external import (
    _api_key,
    _has_webhook_entry,
    _key_reference,
    _map_webhook_inputs,
    _safe_headers,
    router,
)


def test_external_workflow_api_accepts_bearer_or_x_api_key() -> None:
    assert _api_key("Bearer qz_wf_token", None) == "qz_wf_token"
    assert _api_key(None, " qz_wf_header ") == "qz_wf_header"
    assert _api_key("Basic ignored", None) == ""


def test_external_workflow_request_logging_redacts_credentials() -> None:
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/external/workflow-apps/example/run",
            "headers": [
                (b"authorization", b"Bearer secret-value"),
                (b"x-api-key", b"secret-value"),
                (b"content-type", b"application/json"),
            ],
        }
    )

    assert _safe_headers(request) == {
        "authorization": "[REDACTED]",
        "x-api-key": "[REDACTED]",
        "content-type": "application/json",
    }
    assert _key_reference("qz_wf_1234567890_secret") == "qz_wf_12345678..."


def test_external_workflow_api_uses_published_tool_id_not_workspace_tool_key() -> None:
    paths = {route.path for route in router.routes}
    assert "/workflow-apps/{workflow_app_id}/run" in paths
    assert "/workflow-tools/{workflow_app_id}/run" in paths
    assert "/workflow-apps/{workflow_app_id}/webhook" in paths
    assert all("{tool_key}" not in path for path in paths)


def test_external_workflow_api_is_mounted_under_public_external_namespace() -> None:
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'app.include_router(workflow_external.router, prefix="/api/v1/external"' in source
    assert 'app.include_router(workflow_app.router, prefix="/api/v1/workflow-apps"' in source


def test_webhook_entry_must_exist_in_published_snapshot() -> None:
    assert _has_webhook_entry({"nodes": [{"id": "hook", "type": "webhook"}]}) is True
    assert _has_webhook_entry({"nodes": [{"id": "start", "type": "start"}]}) is False


def test_webhook_payload_maps_only_published_contract_fields() -> None:
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/hook",
            "query_string": b"source=crm",
            "headers": [(b"authorization", b"Bearer secret"), (b"x-trace-id", b"trace-1")],
        }
    )
    schema = {
        "properties": {
            "customerId": {"type": "string"},
            "body": {"type": "object"},
            "query": {"type": "object"},
            "headers": {"type": "object"},
            "method": {"type": "string"},
        }
    }

    mapped = _map_webhook_inputs({"customerId": "c-1", "ignored": True}, schema, request)

    assert mapped == {
        "customerId": "c-1",
        "body": {"customerId": "c-1", "ignored": True},
        "query": {"source": "crm"},
        "headers": {"authorization": "[REDACTED]", "x-trace-id": "trace-1"},
        "method": "POST",
    }


def test_external_workflow_response_declares_and_preserves_utf8() -> None:
    response = JSONResponse(
        content=jsonable_encoder({"outputs": {"result": "我是个帅哥"}}),
        media_type="application/json; charset=utf-8",
    )

    assert response.headers["content-type"] == "application/json; charset=utf-8"
    assert response.body.decode("utf-8") == '{"outputs":{"result":"我是个帅哥"}}'
