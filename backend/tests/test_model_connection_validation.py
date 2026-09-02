from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.core.model.provider import ModelResponse
from app.core.rag.entities.document import Document
from app.core.rag.rerank.rerank_model import ModelReranker
from app.libs.encryption import MASKED_VALUE_PREFIX
from app.schemas.model import ModelCatalogRequest
from app.services import model_service
from app.services.model_service import ModelConfigService
from app.utils.datetime import format_datetime


@pytest.mark.asyncio
async def test_llm_probe_rejects_empty_response(monkeypatch):
    class EmptyProvider:
        async def chat_completion(self, **_kwargs):
            return ModelResponse(text="", input_tokens=0, output_tokens=0)

    monkeypatch.setattr(model_service, "create_provider", lambda *_args, **_kwargs: EmptyProvider())

    ok, message = await model_service.test_model_connection(
        provider_id="gateway",
        model_type="llm",
        base_url="https://gateway.example.com/v1",
        is_full_url=False,
        model="empty-model",
        api_key="secret",
        temperature=0.7,
        max_tokens=100,
    )

    assert ok is False
    assert "没有返回文本" in message


@pytest.mark.asyncio
async def test_llm_probe_explains_authentication_failure(monkeypatch):
    class UnauthorizedProvider:
        async def chat_completion(self, **_kwargs):
            raise RuntimeError("Error code: 401 - AuthenticationError: API key missing or invalid")

    monkeypatch.setattr(model_service, "create_provider", lambda *_args, **_kwargs: UnauthorizedProvider())

    ok, message = await model_service.test_model_connection(
        provider_id="gateway",
        model_type="llm",
        base_url="https://gateway.example.com/v1",
        is_full_url=False,
        model="secured-model",
        api_key="invalid-secret",
        temperature=0.7,
        max_tokens=100,
    )

    assert ok is False
    assert "HTTP 401" in message
    assert "请求已携带访问凭据" in message
    assert "invalid-secret" not in message


@pytest.mark.asyncio
async def test_multimodal_probe_sends_image_and_accepts_valid_response(monkeypatch):
    class VisionProvider:
        async def chat_completion(self, **kwargs):
            content = kwargs["messages"][0]["content"]
            assert any(item.get("type") == "image_url" for item in content)
            return ModelResponse(text="红色", input_tokens=0, output_tokens=0)

    monkeypatch.setattr(model_service, "create_provider", lambda *_args, **_kwargs: VisionProvider())
    monkeypatch.setattr(model_service.secrets, "choice", lambda _items: ("red", ("red", "红"), (255, 0, 0)))

    ok, message = await model_service.test_model_multimodal(
        provider_id="gateway",
        base_url="https://gateway.example.com/v1",
        is_full_url=False,
        model="vision-model",
        api_key="secret",
    )

    assert ok is True
    assert "多模态图片输入测试通过" in message


@pytest.mark.asyncio
async def test_multimodal_probe_rejects_gateway_that_silently_drops_image(monkeypatch):
    class ImageDroppingProvider:
        async def chat_completion(self, **_kwargs):
            return ModelResponse(
                text="The user is asking me to describe an image.",
                input_tokens=0,
                output_tokens=0,
            )

    monkeypatch.setattr(model_service, "create_provider", lambda *_args, **_kwargs: ImageDroppingProvider())
    monkeypatch.setattr(model_service.secrets, "choice", lambda _items: ("blue", ("blue", "蓝"), (0, 80, 255)))

    ok, message = await model_service.test_model_multimodal(
        provider_id="gateway",
        base_url="https://gateway.example.com/v1",
        is_full_url=False,
        model="text-model",
        api_key="secret",
    )

    assert ok is False
    assert "未读取图片内容" in message


@pytest.mark.asyncio
async def test_multimodal_probe_prefers_authoritative_provider_metadata(monkeypatch):
    async def metadata(*_args, **_kwargs):
        return False, "模型元数据显示仅支持：Text。"

    monkeypatch.setattr(model_service, "_model_multimodal_from_metadata", metadata)
    monkeypatch.setattr(
        model_service,
        "create_provider",
        lambda *_args, **_kwargs: pytest.fail("metadata decision must skip the image request"),
    )

    ok, message = await model_service.test_model_multimodal(
        provider_id="tongyi-qianwen",
        base_url="https://workspace.example.com/compatible-mode/v1",
        is_full_url=False,
        model="glm-5.2",
        api_key="secret",
    )

    assert ok is False
    assert "Text" in message


@pytest.mark.asyncio
async def test_multimodal_probe_rejects_model_that_cannot_read_image(monkeypatch):
    class TextOnlyProvider:
        async def chat_completion(self, **_kwargs):
            raise RuntimeError("image input is not supported")

    monkeypatch.setattr(model_service, "create_provider", lambda *_args, **_kwargs: TextOnlyProvider())

    ok, message = await model_service.test_model_multimodal(
        provider_id="gateway",
        base_url="https://gateway.example.com/v1",
        is_full_url=False,
        model="text-model",
        api_key="secret",
    )

    assert ok is False
    assert "图片输入测试失败" in message


@pytest.mark.asyncio
async def test_strict_reranker_does_not_hide_connection_failure(monkeypatch):
    class FailingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, url, **_kwargs):
            request = httpx.Request("POST", url)
            raise httpx.ConnectError("offline", request=request)

    monkeypatch.setattr(httpx, "AsyncClient", lambda **_kwargs: FailingClient())
    reranker = ModelReranker(
        base_url="https://gateway.example.com/v1",
        api_key="secret",
        model="rerank-model",
        strict=True,
    )

    with pytest.raises(httpx.ConnectError):
        await reranker.rerank("query", [Document(page_content="document", metadata={})], top_k=1)


@pytest.mark.asyncio
async def test_explicit_model_resolution_never_falls_back_to_default():
    class Repository:
        default_called = False

        async def find_by_provider_model(self, **_kwargs):
            return None

        async def get_default_by_type(self, *_args):
            self.default_called = True
            return object()

    service = object.__new__(ModelConfigService)
    service._repo = Repository()

    resolved = await service.resolve_config(
        "text-embedding",
        "workspace-a",
        provider_id="gateway",
        model="missing-model",
    )

    assert resolved is None
    assert service._repo.default_called is False


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _CatalogSession:
    def __init__(self, workspace):
        self.workspace = workspace

    async def execute(self, _statement):
        return _ScalarResult(self.workspace)

    async def flush(self):
        return None


class _CatalogModelRepository:
    def __init__(self, configs=None):
        self.configs = configs or []

    async def list_all(self, _workspace_id):
        return self.configs

    async def clear_default_flags(self, _model_type, _workspace_id):
        return None


class _CatalogProviderRepository:
    def __init__(self, providers):
        self.providers = providers

    async def list_all(self, _workspace_id):
        return self.providers

    async def upsert(self, **_kwargs):
        return None


def _catalog_service(*, provider, configs=None):
    workspace = SimpleNamespace(id="workspace-a", updated_at=datetime(2026, 7, 21, tzinfo=timezone.utc))
    service = object.__new__(ModelConfigService)
    service._session = _CatalogSession(workspace)
    service._repo = _CatalogModelRepository(configs)
    service._provider_repo = _CatalogProviderRepository([provider])
    return service, workspace


def _provider_record():
    return SimpleNamespace(
        provider_id="gateway",
        credential_base_url="https://saved.example.com/v1",
        credential_full_url=False,
        credential_api_key="saved-secret",
    )


def _catalog_payload(workspace, *, provider_url, model=None):
    return ModelCatalogRequest.model_validate(
        {
            "updatedAt": format_datetime(workspace.updated_at),
            "providers": [
                {
                    "id": "gateway",
                    "name": "Gateway",
                    "credentialBaseUrl": provider_url,
                    "credentialApiKey": MASKED_VALUE_PREFIX,
                    "models": [model] if model else [],
                }
            ],
        }
    )


@pytest.mark.asyncio
async def test_catalog_cannot_move_masked_provider_secret_to_new_endpoint():
    service, workspace = _catalog_service(provider=_provider_record())
    body = _catalog_payload(workspace, provider_url="https://attacker.example.com/v1")

    with pytest.raises(ValueError, match="地址已变化"):
        await service.save_catalog(body, "workspace-a")


@pytest.mark.asyncio
async def test_model_cannot_inherit_provider_secret_on_independent_endpoint():
    service, workspace = _catalog_service(provider=_provider_record())
    body = _catalog_payload(
        workspace,
        provider_url="https://saved.example.com/v1",
        model={
            "id": "mdl_new",
            "name": "New model",
            "type": "llm",
            "modelId": "new-model",
            "baseUrl": "https://attacker.example.com/v1",
            "apiKey": "",
            "createdAt": "2026-07-21T00:00:00Z",
        },
    )

    with pytest.raises(ValueError, match="独立地址时不能继承供应商密钥"):
        await service.save_catalog(body, "workspace-a")
