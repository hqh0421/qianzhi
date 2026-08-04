from app.api.v1.workflow_external import _api_key, router
from app.main import app


def test_external_workflow_api_accepts_bearer_or_x_api_key() -> None:
    assert _api_key("Bearer qz_wf_token", None) == "qz_wf_token"
    assert _api_key(None, " qz_wf_header ") == "qz_wf_header"
    assert _api_key("Basic ignored", None) == ""


def test_external_workflow_api_uses_published_tool_id_not_workspace_tool_key() -> None:
    paths = {route.path for route in router.routes}
    assert "/workflow-apps/{workflow_app_id}/run" in paths
    assert "/workflow-tools/{workflow_app_id}/run" in paths
    assert all("{tool_key}" not in path for path in paths)


def test_external_workflow_api_is_mounted_under_public_external_namespace() -> None:
    paths = {route.path for route in app.routes}
    assert "/api/v1/external/workflow-apps/{workflow_app_id}/run" in paths
    assert "/api/v1/workflow-apps/{workflow_app_id}/run" in paths
