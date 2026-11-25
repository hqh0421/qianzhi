"""模型市场目录同步服务的纯函数层单测（不依赖 DB / 网络）。"""

import json

import pytest

from app.services.model_marketplace_sync_service import (
    QIANZHI_TO_MODELSDV,
    MarketplaceSyncError,
    MODEL_TYPE_MAP,
    extract_provider_map,
    extract_snapshot_payload,
    normalize_marketplace,
)


def _snapshot_js(payload: dict) -> str:
    """按 models.dev 构建产物的形态包装一段 snapshot.js（数据包在 providers 下）。"""
    wrapped = {"providers": payload}
    return "const data = /* @__PURE__ */ JSON.parse(" + json.dumps(json.dumps(wrapped)) + ")\nexport { data }"


def _sample_providers() -> dict:
    return {
        "google": {
            "id": "google",
            "name": "Google",
            "doc": "https://ai.google.dev",
            "api": "https://generativelanguage.googleapis.com/v1beta/openai",
            "models": {
                "gemini-4-pro": {
                    "id": "gemini-4-pro",
                    "name": "Gemini 4 Pro",
                    "type": "chat",
                    "reasoning": True,
                    "tool_call": True,
                    "limit": {"context": 1_048_576, "output": 65_536},
                    "modalities": {"input": ["text", "image", "pdf"], "output": ["text"]},
                    "cost": {"input": 1.2, "output": 5.3, "cache_read": 0.3},
                    "release_date": "2026-11-10",
                    "last_updated": "2026-11-10",
                    "knowledge": "2026-06",
                },
                "gemini-4-legacy": {
                    "id": "gemini-4-legacy",
                    "name": "Gemini 4 Legacy",
                    "status": "deprecated",
                },
                "gemini-4-badlimit": {
                    "id": "gemini-4-badlimit",
                    "name": "Gemini 4 BadLimit",
                    "limit": {"context": "unknown", "output": None},
                },
            },
        },
        "embedding-lab": {
            "id": "embedding-lab",
            "name": "Embedding Lab",
            "models": {
                "emb-1": {"id": "emb-1", "name": "Emb 1", "type": "embedding"},
                "rerank-1": {"id": "rerank-1", "name": "Rerank 1", "type": "reranking"},
                "weird-1": {"id": "weird-1", "name": "Weird 1", "type": "decision"},
                "no-id": {"name": "缺失 id 的条目应被跳过"},
            },
        },
    }


def test_extract_snapshot_payload_parses_generated_snapshot_js():
    payload = extract_snapshot_payload(_snapshot_js(_sample_providers()))
    assert "google" in payload["providers"]

    # 顶层直接是 ProviderMap（api.json 形态）也能识别
    assert extract_provider_map({"some-provider": {"id": "some-provider"}})


def test_extract_snapshot_payload_rejects_garbage():
    with pytest.raises(MarketplaceSyncError):
        extract_snapshot_payload("const data = 42")
    with pytest.raises(MarketplaceSyncError):
        extract_provider_map({"providers": "not-a-map"})
    with pytest.raises(MarketplaceSyncError):
        extract_provider_map({})


def test_normalize_maps_types_aliases_and_extracts_fields():
    provider_rows, model_rows = normalize_marketplace(_sample_providers())
    providers = {row["provider_id"]: row for row in provider_rows}

    # 供应商行：别名映射到千智 ID（gemini <- google），携带模型计数
    assert providers["google"]["qianzhi_provider_id"] == "gemini"
    assert providers["google"]["api_base_url"].startswith("https://generativelanguage")
    assert providers["google"]["model_count"] == 3
    # 未映射供应商 qianzhi_provider_id 为空
    assert providers["embedding-lab"]["qianzhi_provider_id"] == ""

    models = {(row["provider_id"], row["model_id"]): row for row in model_rows}
    # 类型映射：chat->llm / embedding->text-embedding / reranking->rerank / 其他->other
    assert models[("google", "gemini-4-pro")]["model_type"] == "llm"
    assert models[("embedding-lab", "emb-1")]["model_type"] == "text-embedding"
    assert models[("embedding-lab", "rerank-1")]["model_type"] == "rerank"
    assert models[("embedding-lab", "weird-1")]["model_type"] == "other"

    pro = models[("google", "gemini-4-pro")]
    assert pro["context_window"] == 1_048_576
    assert pro["max_output_tokens"] == 65_536
    assert pro["reasoning"] is True
    assert pro["supports_image_input"] is True
    assert pro["supports_audio_input"] is False
    assert pro["price_input"] == 1.2
    assert pro["price_output"] == 5.3
    assert pro["price_cache_read"] == 0.3
    assert pro["status"] is None

    # 非法 limit 归零而不是抛错；缺失 id 的模型被跳过
    assert models[("google", "gemini-4-badlimit")]["context_window"] == 0
    assert ("embedding-lab", "no-id") not in models


def test_type_map_covers_runtime_supported_categories():
    assert set(MODEL_TYPE_MAP.values()) == {
        "llm",
        "text-embedding",
        "rerank",
        "image-generation",
        "video-generation",
        "tts",
    }


def test_alias_table_targets_builtin_providers():
    from app.services.model_provider_catalog import DEFAULT_PROVIDER_META

    for qianzhi_id in QIANZHI_TO_MODELSDV:
        assert qianzhi_id in DEFAULT_PROVIDER_META, qianzhi_id
    # 高频供应商必须可映射
    for required in ("openai", "anthropic", "gemini", "tongyi-qianwen", "zhipu-ai", "deepseek", "moonshot"):
        assert required in QIANZHI_TO_MODELSDV
