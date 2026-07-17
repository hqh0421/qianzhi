from pathlib import Path
import unittest

from app.tasks.knowledge_tasks import _require_workspace_id


class KnowledgeTaskWorkspaceScopeTests(unittest.TestCase):
    def test_worker_rejects_missing_workspace_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "缺少 workspace_id"):
            _require_workspace_id("  ")

    def test_worker_normalizes_workspace_id_before_queries(self) -> None:
        self.assertEqual(_require_workspace_id(" workspace-a "), "workspace-a")

    def test_index_task_keeps_every_tenant_sensitive_model_scoped(self) -> None:
        source = Path("app/tasks/knowledge_tasks.py").read_text(encoding="utf-8")
        for model_name in (
            "KnowledgeDocument",
            "KnowledgeBase",
            "ModelConfig",
            "KnowledgeProcessRule",
            "DocumentSegment",
        ):
            with self.subTest(model=model_name):
                self.assertIn(f"{model_name}.workspace_id == workspace_id", source)

