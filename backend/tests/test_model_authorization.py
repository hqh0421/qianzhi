"""Keep model configuration reads inside the fixed capability matrix."""

import unittest
from pathlib import Path


class ModelAuthorizationTests(unittest.TestCase):
    def test_model_read_endpoints_require_model_read_capability(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "model.py").read_text(encoding="utf-8")
        for endpoint in ("get_model_config", "get_model_catalog", "get_rerank_models", "get_embedding_models"):
            start = source.index(f"async def {endpoint}")
            next_endpoint = source.find("\n\n@router", start + 1)
            signature = source[start : next_endpoint if next_endpoint != -1 else None]
            self.assertIn('require_workspace_capability("model.read")', signature)

    def test_model_mutations_write_audit_events_without_api_keys(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "model.py").read_text(encoding="utf-8")
        self.assertIn('action="model.config.saved"', source)
        self.assertIn('action="model.catalog.saved"', source)
        self.assertIn('action="model.default.changed"', source)
        self.assertNotIn('metadata={"apiKey"', source)

    def test_connection_probe_never_uses_default_model_fallback(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "model.py").read_text(encoding="utf-8")
        start = source.index("async def test_model(")
        end = source.index("\n\n# ── 设置默认模型", start)
        endpoint = source[start:end]
        self.assertIn("get_exact_config", endpoint)
        self.assertNotIn("resolve_config", endpoint)
