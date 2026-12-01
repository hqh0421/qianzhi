"""Authorization contracts for worker, stream, and object-storage boundaries."""

import unittest
from pathlib import Path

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
        self.assertIn(
            "_stream_workflow_events(body, context.workspace_id, context.user.id if context.user else None)",
            source,
        )
        self.assertIn("workspace_id=tenant_id", source)
        self.assertIn("actor_user_id=actor_user_id", source)

    def test_agent_chat_forwards_the_authenticated_actor(self) -> None:
        source = (ROOT / "api" / "v1" / "agent.py").read_text(encoding="utf-8")
        start = source.index("async def run_agent_chat(")
        endpoint = source[start : source.index('@router.post("/chat/stream")', start)]
        self.assertIn(
            'context: WorkspaceContext = Depends(require_workspace_capability("workflow.run"))',
            endpoint,
        )
        self.assertIn(
            "trusted_actor_id=context.user.id if context.user else None",
            endpoint,
        )

    def test_workspace_download_remains_a_non_cacheable_authorized_proxy(self) -> None:
        source = (ROOT / "api" / "v1" / "file.py").read_text(encoding="utf-8")
        start = source.index("async def workspace_download_file(")
        endpoint = source[start:]
        self.assertIn('require_workspace_capability("file.read")', endpoint)
        self.assertIn(
            "get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)",
            endpoint,
        )
        self.assertIn('"Cache-Control": "private, no-store"', endpoint)
        self.assertNotIn("get_presigned_url", endpoint)
