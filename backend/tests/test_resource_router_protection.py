import unittest
from pathlib import Path

from app.api.v1 import (
    agent,
    agent_registry,
    agent_session,
    conversation,
    file,
    knowledge,
    model,
    workflow,
    workflow_checkpoint,
    workflow_generate_stream,
    workflow_stream,
)
from app.api.v1.identity import current_workspace_context


class ResourceRouterProtectionTests(unittest.TestCase):
    def test_checkpoint_router_precedes_generic_workflow_id_route(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
        self.assertLess(
            source.index("app.include_router(workflow_checkpoint.router"),
            source.index("app.include_router(workflow.router"),
        )

    def test_every_resource_router_requires_workspace_context_by_default(self) -> None:
        routers = {
            "agent": agent.router,
            "agent_registry": agent_registry.router,
            "agent_session": agent_session.router,
            "conversation": conversation.router,
            "file": file.router,
            "knowledge": knowledge.router,
            "model": model.router,
            "workflow": workflow.router,
            "workflow_checkpoint": workflow_checkpoint.router,
            "workflow_generate_stream": workflow_generate_stream.router,
            "workflow_stream": workflow_stream.router,
        }
        for name, router in routers.items():
            with self.subTest(router=name):
                self.assertIn(
                    current_workspace_context,
                    [dependency.dependency for dependency in router.dependencies],
                )

