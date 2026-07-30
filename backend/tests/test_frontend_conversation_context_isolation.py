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

    def test_conversation_history_load_cannot_overwrite_a_background_stream(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")

        self.assertIn(
            "const targetContextKey = useConversationStore.getState().contextKey",
            page,
        )
        self.assertIn(
            "latestStore.getContextSnapshot(targetContextKey).isGenerating",
            page,
        )
        self.assertIn(
            "targetContextKey,\n        )",
            page,
        )

    def test_sidebar_actions_remain_visible_and_workflow_rename_is_inline(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
        styles = (WEB / "app" / "page.css").read_text(encoding="utf-8")

        self.assertIn('aria-label={`管理会话：${displayConversationTitle(conv.title)}`}', page)
        self.assertIn("{conv.pinned ? '取消置顶' : '置顶'}", page)
        self.assertIn('aria-label="工作流名称"', page)
        self.assertIn('onBlur={() => void submitConversationRename(conv)}', page)
        self.assertIn("onBlur={() => void commitWorkflowRename(item)}", page)
        self.assertIn("void commitWorkflowRename(item)", page)
        self.assertIn("void updateWorkflowPinned(item)", page)
        self.assertIn('className="sidebarDeleteOverlay"', page)
        self.assertNotIn("window.prompt('重命名工作流'", page)
        self.assertNotIn("window.confirm(", page)
        self.assertNotIn('<button title="更多" type="button"><MoreHorizontal', page)
        self.assertIn("grid-template-columns: minmax(0, 1fr) 24px;", styles)
        self.assertIn(".workflowMenu {\n", styles)
        workflow_menu_styles = styles.split(".workflowMenu {\n", 1)[1].split("}\n", 1)[0]
        self.assertIn("grid-column: 1 / -1;", workflow_menu_styles)
        self.assertNotIn("position: absolute;", workflow_menu_styles)
        self.assertIn("toWorkflowSavePayload(nextWorkflow)", page)
        self.assertIn("apiPatch<{ workflow?: WorkflowDefinition }>", page)
        self.assertIn("`/workflows/${item.id}`,\n        { name },", page)
        self.assertIn("<WorkflowIcon", page)
        self.assertIn(".sidebarGroup .sidebarConversationBtn,\n.sidebarConversationRename input", styles)

    def test_sidebar_history_load_failure_is_retryable_and_keeps_existing_items(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
        start = page.index("async function loadSidebarConversations()")
        end = page.index("\n  async function deleteSidebarConversation", start)
        load_flow = page[start:end]

        self.assertIn("setSidebarConversationsError(null)", load_flow)
        self.assertIn("setSidebarConversationsError(", load_flow)
        self.assertNotIn("setSidebarConversations([])", load_flow)
        self.assertIn('className="sidebarConversationError"', page)
        self.assertIn("void loadSidebarConversations()", page)

    def test_first_send_creates_history_before_starting_the_background_stream(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
        store = (WEB / "stores" / "conversation.ts").read_text(encoding="utf-8")
        start = page.index("async function handleChatSend")
        end = page.index("async function approvePendingToolCalls", start)
        send_flow = page[start:end]

        self.assertIn("streamConversationId = created.conversation.id", send_flow)
        self.assertIn("chatContextKey = conversation.promoteChatContext", send_flow)
        self.assertLess(
            send_flow.index("'/conversations/conversations'"),
            send_flow.index("await agentChatSend"),
        )
        self.assertIn(
            "promoteChatContext: (conversationId: string, contextKey: string) => string",
            store,
        )


if __name__ == "__main__":
    unittest.main()
