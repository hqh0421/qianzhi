"""Guard against role checks being removed from conversation write endpoints."""

import unittest
from pathlib import Path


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
            "update_conversation",
            "list_messages",
            "add_message",
            "truncate_conversation_from_message",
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
        self.assertIn('action="conversation.rewound"', source)

    def test_conversation_update_refreshes_server_generated_fields_before_serializing(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "conversation.py").read_text(encoding="utf-8")
        start = source.index("async def update_conversation")
        end = source.index('\n\n@router.get("/conversations/{conversation_id}/messages")', start)
        endpoint = source[start:end]

        self.assertIn("await session.commit()", endpoint)
        self.assertIn("await session.refresh(row)", endpoint)
        self.assertLess(
            endpoint.index("await session.refresh(row)"),
            endpoint.index("_conversation_to_dict(row)"),
        )
