import unittest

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

