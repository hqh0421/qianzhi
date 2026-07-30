"""Guard against role checks being removed from conversation write endpoints."""

from pathlib import Path
import unittest


class ConversationAuthorizationTests(unittest.TestCase):
    def test_mutating_conversation_endpoints_require_workflow_run(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "conversation.py").read_text(encoding="utf-8")
        for endpoint in (
            "list_conversations",
            "list_conversations_by_surface",
            "create_generic_conversation",
            "get_or_create_default_conversation",
            "create_conversation",
            "rename_conversation",
            "delete_conversation",
            "list_messages",
            "add_message",
        ):
            start = source.index(f"async def {endpoint}")
            next_endpoint = source.find("\n\n@router", start + 1)
            signature = source[start : next_endpoint if next_endpoint != -1 else None]
            self.assertIn('require_workspace_capability("workflow.run")', signature)

    def test_agent_session_resolution_requires_workflow_run(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "agent_session.py").read_text(encoding="utf-8")
        start = source.index("async def resolve_session")
        signature = source[start:]
        self.assertIn('require_workspace_capability("workflow.run")', signature)

    def test_conversation_audits_do_not_include_message_content(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "conversation.py").read_text(encoding="utf-8")
        self.assertIn('action="conversation.message_added"', source)
        audit_start = source.index('action="conversation.message_added"')
        audit_block = source[audit_start : source.index("\n        )", audit_start)]
        self.assertNotIn("body.content", audit_block)
