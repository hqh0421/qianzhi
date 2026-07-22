"""Authorization contracts for worker, stream, and object-storage boundaries."""

from pathlib import Path
import unittest


ROOT = Path(__file__).parents[1] / "app"


class BackgroundAuthorizationTests(unittest.TestCase):
    def test_knowledge_workers_require_and_apply_workspace_scope(self) -> None:
        source = (ROOT / "tasks" / "knowledge_tasks.py").read_text(encoding="utf-8")
        self.assertIn("workspace_id = _require_workspace_id(workspace_id)", source)
        self.assertIn("KnowledgeDocument.workspace_id == workspace_id", source)
        self.assertIn("KnowledgeBase.workspace_id == workspace_id", source)

    def test_sse_stream_passes_the_authenticated_workspace_to_every_worker_step(self) -> None:
        source = (ROOT / "api" / "v1" / "workflow_stream.py").read_text(encoding="utf-8")
        self.assertIn('Depends(require_workspace_capability("workflow.run"))', source)
        self.assertIn("_stream_workflow_events(body, context.workspace_id)", source)
        self.assertIn("workspace_id=tenant_id", source)
        self.assertIn("tenant_id=tenant_id", source)

    def test_workspace_download_remains_a_non_cacheable_authorized_proxy(self) -> None:
        source = (ROOT / "api" / "v1" / "file.py").read_text(encoding="utf-8")
        start = source.index("async def workspace_download_file(")
        endpoint = source[start:]
        self.assertIn('require_workspace_capability("file.read")', endpoint)
        self.assertIn("get_file(file_id, DEFAULT_WORKSPACE_ID())", endpoint)
        self.assertIn('"Cache-Control": "private, no-store"', endpoint)
        self.assertNotIn("get_presigned_url", endpoint)
