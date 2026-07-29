import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"


class FrontendConversationContextIsolationTests(unittest.TestCase):
    def test_background_stream_updates_are_scoped_to_the_origin_context(self) -> None:
        store = (WEB / "stores" / "conversation.ts").read_text(encoding="utf-8")
        agent_stream = (WEB / "hooks" / "use-agent-chat-stream.ts").read_text(encoding="utf-8")
        workflow_stream = (WEB / "hooks" / "use-generate-stream.ts").read_text(encoding="utf-8")

        self.assertIn("contextSnapshots[targetKey] = updater", store)
        self.assertIn("startNewChatContext", store)
        self.assertIn("promoteChatContext", store)
        self.assertIn(":chat:draft:", store)
        self.assertIn("getContextSnapshot(contextKey)", agent_stream)
        self.assertIn("getContextSnapshot(contextKey)", workflow_stream)
        self.assertIn("Map<string, AbortController>", agent_stream)
        self.assertIn("Map<string, AbortController>", workflow_stream)

    def test_chat_and_workflow_completion_do_not_switch_or_mutate_each_other(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")

        self.assertIn(
            "conversation.setConversationId(editMeta.conversationId, workflowContextKey)",
            page,
        )
        self.assertIn(
            "conversation.setConversationId(meta.conversationId, chatContextKey)",
            page,
        )
        self.assertNotIn("isGenerating={isGeneratingWorkflow}", page)
        self.assertIn("cancelAgentChat(chatContextKey)", page)
        self.assertIn("{ activateModule: false }", page)


if __name__ == "__main__":
    unittest.main()
