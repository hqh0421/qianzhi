import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "frontend"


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
        controller = (WEB / "features" / "conversations" / "hooks" / "use-conversation-list-controller.ts").read_text(
            encoding="utf-8"
        )

        self.assertIn(
            "const targetContextKey = activateConversationContext(conversation.id)",
            controller,
        )
        self.assertIn(
            "isConversationContextGenerating(targetContextKey)",
            controller,
        )
        self.assertIn(
            "targetContextKey,\n        )",
            controller,
        )

    def test_sidebar_actions_remain_visible_and_workflow_rename_is_inline(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
        conversation_row = (
            WEB / "features" / "conversations" / "components" / "sidebar-conversation-row.tsx"
        ).read_text(encoding="utf-8")
        workflow_row = (WEB / "features" / "workflows" / "components" / "sidebar-workflow-row.tsx").read_text(
            encoding="utf-8"
        )
        workflow_controller = (WEB / "features" / "workflows" / "hooks" / "use-workflow-list-controller.ts").read_text(
            encoding="utf-8"
        )
        workflow_api = (WEB / "features" / "workflows" / "api" / "workflows.ts").read_text(encoding="utf-8")
        delete_dialog = (WEB / "features" / "workspace" / "components" / "sidebar-delete-dialog.tsx").read_text(
            encoding="utf-8"
        )
        styles = (WEB / "app" / "page.css").read_text(encoding="utf-8")

        self.assertIn("aria-label={`管理会话：${displayConversationTitle(conv.title)}`}", conversation_row)
        self.assertIn("{conv.pinned ? '取消置顶' : '置顶'}", conversation_row)
        self.assertIn('aria-label="工作流名称"', workflow_row)
        self.assertIn("onBlur={() => void onSubmitRename(conv)}", conversation_row)
        self.assertIn("onBlur={() => void onSubmitRename(item)}", workflow_row)
        self.assertIn('className="sidebarDeleteOverlay"', delete_dialog)
        self.assertNotIn("window.prompt('重命名工作流'", workflow_controller)
        self.assertNotIn("window.confirm(", workflow_controller)
        self.assertIn("grid-template-columns: minmax(0, 1fr) 24px;", styles)
        self.assertIn(".workflowMenu {\n", styles)
        workflow_menu_styles = styles.split(".workflowMenu {\n", 1)[1].split("}\n", 1)[0]
        self.assertIn("grid-column: 1 / -1;", workflow_menu_styles)
        self.assertNotIn("position: absolute;", workflow_menu_styles)
        self.assertIn("toWorkflowSavePayload(nextWorkflow)", page)
        self.assertIn("apiPatch<{ workflow?: WorkflowDefinition }>", workflow_api)
        self.assertIn("patchWorkflow(item.id, { name })", workflow_controller)
        self.assertIn(".sidebarGroup .sidebarConversationBtn,\n.sidebarConversationRename input", styles)

    def test_sidebar_history_load_failure_is_retryable_and_keeps_existing_items(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
        controller = (WEB / "features" / "conversations" / "hooks" / "use-conversation-list-controller.ts").read_text(
            encoding="utf-8"
        )
        status = (WEB / "features" / "conversations" / "components" / "sidebar-conversation-status.tsx").read_text(
            encoding="utf-8"
        )
        start = controller.index("const loadConversations = useCallback")
        end = controller.index("\n  useEffect", start)
        load_flow = controller[start:end]

        self.assertIn("setError(null)", load_flow)
        self.assertIn("setError(", load_flow)
        self.assertNotIn("setConversations([])", load_flow)
        self.assertIn('className="sidebarConversationError"', status)
        self.assertIn("void loadSidebarConversations()", page)

    def test_first_send_creates_history_before_starting_the_background_stream(self) -> None:
        page = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
        store = (WEB / "stores" / "conversation.ts").read_text(encoding="utf-8")
        start = page.index("async function handleChatSend")
        end = page.index("function requestWorkflowRun", start)
        send_flow = page[start:end]

        self.assertIn("streamConversationId = created.conversation.id", send_flow)
        self.assertIn("chatContextKey = conversation.promoteChatContext", send_flow)
        self.assertLess(
            send_flow.index("createWorkspaceConversation"),
            send_flow.index("await agentChatSend"),
        )
        self.assertIn(
            "promoteChatContext: (conversationId: string, contextKey: string) => string",
            store,
        )


if __name__ == "__main__":
    unittest.main()
