import pytest

from app.api.v1.model import SetDefaultRequest
from app.schemas.model import ModelCatalogRequest, ModelConfigRequest
from app.services.model_provider_catalog import DEFAULT_PROVIDER_META


def test_builtin_provider_catalog_tracks_ragflow_reference():
    assert len(DEFAULT_PROVIDER_META) >= 60
    assert {
        "openai",
        "anthropic",
        "gemini",
        "deepseek",
        "moonshot",
        "tongyi-qianwen",
        "zhipu-ai",
        "siliconflow",
        "siliconflow-intl",
        "fastembed",
        "builtin",
        "n1n",
        "ragcon",
        "xiaomi",
        "new-api",
        "openai-compatible",
    } <= set(DEFAULT_PROVIDER_META)
    chat_types = {"llm", "text-embedding", "rerank"}
    media_types = {"image-generation", "video-generation", "tts"}
    assert all(set(meta["supportedTypes"]) <= chat_types | media_types for meta in DEFAULT_PROVIDER_META.values())
    # 媒体生成类型当前仅开放配置（执行协议随媒体生成节点落地），核心供应商必须声明
    for provider_id in ("volcengine", "openai", "openai-compatible"):
        assert set(DEFAULT_PROVIDER_META[provider_id]["supportedTypes"]) & media_types


def test_catalog_accepts_media_generation_model_types():
    payload = {
        "providers": [
            {
                "id": "volcengine",
                "name": "VolcEngine",
                "supportedTypes": ["llm", "image-generation", "video-generation", "tts"],
                "credentialBaseUrl": "https://ark.cn-beijing.volces.com/api/v3",
                "models": [
                    _model("seedream", model_type="image-generation"),
                    _model("jimeng-video", model_type="video-generation"),
                    _model("doubao-tts", model_type="tts"),
                ],
            }
        ]
    }
    catalog = ModelCatalogRequest.model_validate(payload)
    assert [model.type for model in catalog.providers[0].models] == [
        "image-generation",
        "video-generation",
        "tts",
    ]


def test_catalog_rejects_media_model_type_not_supported_by_provider():
    payload = {
        "providers": [
            {
                "id": "chat-only",
                "name": "Chat only",
                "supportedTypes": ["llm"],
                "models": [_model("seedream", model_type="image-generation")],
            }
        ]
    }
    with pytest.raises(ValueError, match="supportedTypes"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_accepts_long_ragflow_model_identifier():
    model_id = "ibm-granite/granite-embedding-278m-multilingual:" + "a" * 64
    catalog = ModelCatalogRequest.model_validate(
        {
            "providers": [
                {
                    "id": "replicate",
                    "name": "Replicate",
                    "supportedTypes": ["text-embedding"],
                    "credentialBaseUrl": "https://api.replicate.com/v1",
                    "models": [
                        {
                            "id": "mdl_long_ragflow_id",
                            "name": "Granite Embedding",
                            "type": "text-embedding",
                            "modelId": model_id,
                            "createdAt": "2026-07-22T00:00:00Z",
                        }
                    ],
                }
            ]
        }
    )
    assert catalog.providers[0].models[0].model_id == model_id


def test_optional_default_model_can_be_cleared():
    request = SetDefaultRequest.model_validate({"modelId": "", "modelType": "text-embedding"})
    assert request.model_id == ""


def test_catalog_accepts_workspace_openai_compatible_provider():
    catalog = ModelCatalogRequest.model_validate(
        {
            "providers": [
                {
                    "id": "company-gateway",
                    "name": "Company Gateway",
                    "credentialBaseUrl": "https://gateway.example.com/v1",
                    "models": [
                        {
                            "id": "mdl_1",
                            "name": "Qwen",
                            "type": "llm",
                            "modelId": "qwen-plus",
                            "createdAt": "2026-07-21T00:00:00Z",
                        }
                    ],
                }
            ]
        }
    )

    provider = catalog.providers[0]
    assert provider.id == "company-gateway"
    assert provider.vendor == "openai-compatible"
    assert provider.supported_types == ["llm", "text-embedding", "rerank"]


def test_catalog_rejects_unsafe_provider_identifier():
    payload = {
        "providers": [{"id": "https://gateway", "name": "Gateway", "models": []}],
    }

    with pytest.raises(ValueError):
        ModelCatalogRequest.model_validate(payload)


def _model(model_id: str, *, model_type: str = "llm", default: bool = False, enabled: bool = True):
    return {
        "id": f"id-{model_type}-{model_id}",
        "name": model_id,
        "type": model_type,
        "modelId": model_id,
        "baseUrl": "https://gateway.example.com/v1",
        "isDefault": default,
        "enabled": enabled,
        "createdAt": "2026-07-21T00:00:00Z",
    }


def test_catalog_rejects_duplicate_model_natural_key():
    payload = {
        "providers": [
            {
                "id": "gateway",
                "name": "Gateway",
                "models": [_model("qwen"), _model("qwen")],
            }
        ]
    }

    with pytest.raises(ValueError, match="重复模型"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_disabled_default_model():
    payload = {
        "providers": [
            {
                "id": "gateway",
                "name": "Gateway",
                "models": [_model("qwen", default=True, enabled=False)],
            }
        ]
    }

    with pytest.raises(ValueError, match="停用模型不能设为默认"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_multiple_defaults_for_same_type():
    payload = {
        "providers": [
            {"id": "gateway-a", "name": "Gateway A", "models": [_model("qwen", default=True)]},
            {"id": "gateway-b", "name": "Gateway B", "models": [_model("deepseek", default=True)]},
        ]
    }

    with pytest.raises(ValueError, match="只能设置一个默认模型"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_model_type_not_supported_by_provider():
    payload = {
        "providers": [
            {
                "id": "chat-only",
                "name": "Chat only",
                "supportedTypes": ["llm"],
                "models": [_model("embed", model_type="text-embedding")],
            }
        ]
    }

    with pytest.raises(ValueError, match="supportedTypes"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_duplicate_model_config_ids_across_providers():
    first = _model("qwen")
    second = _model("deepseek")
    second["id"] = first["id"]
    payload = {
        "providers": [
            {"id": "gateway-a", "name": "Gateway A", "models": [first]},
            {"id": "gateway-b", "name": "Gateway B", "models": [second]},
        ]
    }

    with pytest.raises(ValueError, match="配置标识不能重复"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_model_without_provider_or_model_endpoint():
    payload = {
        "providers": [
            {"id": "gateway", "name": "Gateway", "models": [_model("qwen") | {"baseUrl": ""}]},
        ]
    }

    with pytest.raises(ValueError, match="缺少基础 URL"):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_whitespace_model_name():
    payload = {
        "providers": [
            {
                "id": "gateway",
                "name": "Gateway",
                "credentialBaseUrl": "https://gateway.example.com/v1",
                "models": [_model("qwen") | {"name": "   "}],
            }
        ]
    }

    with pytest.raises(ValueError):
        ModelCatalogRequest.model_validate(payload)


def test_catalog_rejects_non_http_docs_url():
    payload = {
        "providers": [
            {"id": "gateway", "name": "Gateway", "docsUrl": "javascript:alert(1)", "models": []},
        ]
    }

    with pytest.raises(ValueError):
        ModelCatalogRequest.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("providerId", "Bad Provider"),
        ("model", "   "),
        ("baseUrl", "not-a-url"),
    ],
)
def test_legacy_model_config_reuses_strict_catalog_validation(field, value):
    payload = {
        "providerId": "openai",
        "model": "gpt-test",
        "baseUrl": "https://api.openai.com/v1",
    }
    payload[field] = value

    with pytest.raises(ValueError):
        ModelConfigRequest.model_validate(payload)
