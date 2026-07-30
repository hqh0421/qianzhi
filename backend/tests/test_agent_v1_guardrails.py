import unittest

from app.core.agent.runtime import MAX_WEB_SEARCH_CALLS_PER_RUN
from app.core.agent.subagent import SUBAGENT_TOOL_CALL_LIMITS
from app.core.agent.tool_safety import approval_key, approval_required_result, requires_confirmation


class AgentV1GuardrailTests(unittest.TestCase):
    def test_confirmation_key_is_bound_to_exact_arguments(self):
        first = approval_key("file_delete", {"fileId": "file-1", "permanent": False})
        same = approval_key("file_delete", {"permanent": False, "fileId": "file-1"})
        different = approval_key("file_delete", {"fileId": "file-1", "permanent": True})

        self.assertEqual(first, same)
        self.assertNotEqual(first, different)

    def test_side_effecting_tools_require_confirmation_but_reads_do_not(self):
        self.assertTrue(requires_confirmation("edit_workflow", {"operations": []}))
        self.assertTrue(requires_confirmation("table", {"operation": "delete_row"}))
        self.assertFalse(requires_confirmation("table", {"operation": "query_rows"}))
        self.assertFalse(requires_confirmation("edit_workflow", {"operations": []}, dry_run=True))

    def test_approval_modes_follow_the_requested_scope(self):
        self.assertFalse(
            requires_confirmation("file_delete", {"fileId": "file-1"}, approval_mode="full_access")
        )
        self.assertTrue(
            requires_confirmation("web_search", {"query": "审批模式"}, approval_mode="ask_every_time")
        )
        self.assertFalse(
            requires_confirmation("web_search", {"query": "审批模式"}, approval_mode="risk_only")
        )

    def test_approval_result_is_structured_for_a_client_confirmation_flow(self):
        result = approval_required_result("file_delete", {"fileId": "file-1"})

        self.assertTrue(result.ok)
        self.assertTrue(result.data["requiresApproval"])
        self.assertEqual(result.data["tool"], "file_delete")
        self.assertTrue(result.data["approvalKey"])

    def test_research_subagent_has_hard_web_tool_limits(self):
        self.assertEqual(SUBAGENT_TOOL_CALL_LIMITS["web_search"], 15)
        self.assertEqual(SUBAGENT_TOOL_CALL_LIMITS["web_fetch"], 12)

    def test_runtime_retains_a_defense_in_depth_web_search_hard_limit(self):
        self.assertEqual(MAX_WEB_SEARCH_CALLS_PER_RUN, 15)


if __name__ == "__main__":
    unittest.main()
