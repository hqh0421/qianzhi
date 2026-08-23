import httpx
import pytest

from app.services import workspace_skill_import_service as module
from app.services.workspace_skill_import_service import WorkspaceSkillImportService


@pytest.mark.asyncio
async def test_registry_search_normalizes_common_response_shapes(monkeypatch):
    async def allow_url(*_args, **_kwargs):
        return None

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["search"] == "pdf"
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "namespace": "global",
                        "slug": "pdf-toolkit",
                        "name": "PDF Toolkit",
                        "description": "Read PDF files",
                        "latestVersion": "1.2.0",
                    }
                ]
            },
        )

    monkeypatch.setattr(module, "validate_outbound_url", allow_url)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        results = await WorkspaceSkillImportService(client=client).search_registry(
            "https://registry.example", "pdf"
        )
    finally:
        await client.aclose()

    assert results == [
        {
            "namespace": "global",
            "slug": "pdf-toolkit",
            "name": "PDF Toolkit",
            "description": "Read PDF files",
            "version": "1.2.0",
            "sourceUrl": "",
        }
    ]
