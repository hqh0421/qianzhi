"""Tests for workflow guardrails: lint checks, DAG validation, and operation validation.

Coverage:
- lint_workflow: 孤儿节点/死胡同/悬挂边/无效引用/冗余边检测
- workflow_diff: 前后差异比较
- validate_inputs_for_block: 节点配置输入校验
- validate_condition_handle / validate_router_handle: 分支 handle 校验
- validate_source_handle_for_block: 源节点 handle 校验
- _detect_operation_conflicts: 操作冲突检测
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.core.workflow.lint import lint_workflow, workflow_diff


# ── 辅助函数：构建测试用工作流 dict ────────────────────────────

def _make_workflow(
    *,
    wf_id: str = "wf_test",
    nodes: list[dict] | None = None,
    edges: list[dict] | None = None,
) -> dict:
    return {
        "id": wf_id,
        "name": "测试工作流",
        "nodes": nodes or [],
        "edges": edges or [],
    }


def _make_node(
    node_id: str,
    node_type: str = "llm",
    title: str = "",
    config: dict | None = None,
) -> dict:
    return {
        "id": node_id,
        "type": node_type,
        "title": title or node_id,
        "config": config or {},
        "position": {"x": 100, "y": 100},
        "enabled": True,
        "outputs": {},
        "data": {"category": "ai"},
    }


def _make_edge(
    edge_id: str,
    source: str,
    target: str,
    source_handle: str = "source",
    target_handle: str = "target",
) -> dict:
    return {
        "id": edge_id,
        "source": source,
        "target": target,
        "sourceHandle": source_handle,
        "targetHandle": target_handle,
    }


# ── Lint 校验测试 ───────────────────────────────────────────────

class LintWorkflowTest(unittest.TestCase):
    """工作流 lint 校验回归测试。"""

    # ── 正常场景 ──

    def test_valid_workflow_no_issues(self):
        """正确的工作流应无 lint 问题。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", config={"prompt": "hello"}),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertFalse(result["hasIssues"])
        self.assertEqual(result["orphanBlocks"], [])
        self.assertEqual(result["deadEndBlocks"], [])
        self.assertEqual(result["danglingEdges"], [])
        self.assertEqual(result["invalidReferences"], [])
        self.assertEqual(result["redundantEdges"], [])

    # ── 孤儿节点检测 ──

    def test_detects_orphan_blocks(self):
        """应检测到无入边的节点（start/webhook 除外）。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("orphan_llm", "llm", title="孤儿LLM"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertEqual(len(result["orphanBlocks"]), 1)
        self.assertEqual(result["orphanBlocks"][0]["blockId"], "orphan_llm")

    def test_start_node_not_orphan(self):
        """start 节点不被视为孤儿节点。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertEqual(result["orphanBlocks"], [])

    def test_webhook_node_not_orphan(self):
        """webhook 节点不被视为孤儿节点。"""
        wf = _make_workflow(
            nodes=[
                _make_node("webhook_1", "webhook"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "webhook_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertEqual(result["orphanBlocks"], [])

    # ── 死胡同检测 ──

    def test_detects_dead_end_blocks(self):
        """应检测到无出边的节点（end 除外）。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("dead_llm", "llm", title="死胡同LLM"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "dead_llm"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        dead_end_ids = {b["blockId"] for b in result["deadEndBlocks"]}
        self.assertIn("dead_llm", dead_end_ids)

    def test_end_node_not_dead_end(self):
        """end 节点不被视为死胡同。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertEqual(result["deadEndBlocks"], [])

    # ── 悬挂边检测 ──

    def test_detects_dangling_edges(self):
        """应检测到引用不存在节点的边。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "nonexistent"),
                _make_edge("e2", "start", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertEqual(len(result["danglingEdges"]), 1)
        self.assertEqual(result["danglingEdges"][0]["target"], "nonexistent")

    # ── 无效引用检测 ──

    def test_detects_invalid_template_references(self):
        """应检测到引用不存在节点的模板变量。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", config={"prompt": "{{nonexistent.output}}"}),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertTrue(any(r["missingId"] == "nonexistent" for r in result["invalidReferences"]))

    def test_detects_self_references(self):
        """应检测到节点自引用。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", config={"prompt": "{{llm_1.output}}"}),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertTrue(any("own output" in r.get("reason", "") for r in result["invalidReferences"]))

    def test_valid_upstream_reference_no_issue(self):
        """引用上游节点的输出应合法。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", config={"prompt": "{{start.query}}"}),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertFalse(result["hasIssues"])

    def test_downstream_reference_is_invalid(self):
        """引用下游节点的输出应为无效（不是上游）。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", config={"prompt": "{{end.result}}"}),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertTrue(any(
            "upstream" in r.get("reason", "").lower()
            for r in result["invalidReferences"]
        ))

    def test_external_references_are_allowed(self):
        """引用 env/global/variables 等外部命名空间应合法。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", config={"prompt": "用户是 {{env.username}}，设置 {{global.theme}}"}),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        result = lint_workflow(wf)
        self.assertFalse(result["hasIssues"])

    # ── 冗余边检测 ──

    def test_detects_redundant_edges(self):
        """应检测到冗余边（存在替代路径）。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm"),
                _make_node("llm_2", "llm"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "llm_2"),
                _make_edge("e3", "llm_2", "end"),
                # 冗余：start 已经可以通过 llm_1 → llm_2 到达 llm_2
                _make_edge("e4", "start", "llm_2"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertTrue(len(result["redundantEdges"]) > 0)

    # ── 空工作流 ──

    def test_empty_workflow_no_issues(self):
        """空工作流不应有 lint 问题。"""
        wf = _make_workflow()
        result = lint_workflow(wf)
        self.assertFalse(result["hasIssues"])

    def test_single_node_workflow_is_dead_end(self):
        """单节点工作流应检测为死胡同。"""
        wf = _make_workflow(
            nodes=[
                _make_node("start", "start"),
            ],
        )
        result = lint_workflow(wf)
        self.assertTrue(result["hasIssues"])
        self.assertTrue(len(result["deadEndBlocks"]) > 0)


# ── Workflow Diff 测试 ──────────────────────────────────────────

class WorkflowDiffTest(unittest.TestCase):
    """工作流 diff 比较回归测试。"""

    def test_diff_detects_added_nodes(self):
        """应检测到新增节点。"""
        before = _make_workflow(
            nodes=[_make_node("start", "start"), _make_node("end", "end")],
            edges=[_make_edge("e1", "start", "end")],
        )
        after = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", title="新增LLM"),
                _make_node("end", "end"),
            ],
            edges=[_make_edge("e1", "start", "end")],
        )
        diff = workflow_diff(before, after)
        self.assertEqual(len(diff["addedNodes"]), 1)
        self.assertEqual(diff["addedNodes"][0]["id"], "llm_1")
        self.assertEqual(diff["removedNodeIds"], [])
        self.assertEqual(diff["addedEdges"], [])
        self.assertEqual(diff["removedEdgeIds"], [])

    def test_diff_detects_removed_nodes(self):
        """应检测到删除节点。"""
        before = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm"),
                _make_node("end", "end"),
            ],
            edges=[_make_edge("e1", "start", "end")],
        )
        after = _make_workflow(
            nodes=[_make_node("start", "start"), _make_node("end", "end")],
            edges=[_make_edge("e1", "start", "end")],
        )
        diff = workflow_diff(before, after)
        self.assertEqual(diff["removedNodeIds"], ["llm_1"])
        self.assertEqual(diff["addedNodes"], [])

    def test_diff_detects_added_edges(self):
        """应检测到新增边。"""
        before = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm"),
                _make_node("end", "end"),
            ],
            edges=[_make_edge("e1", "start", "llm_1")],
        )
        after = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm"),
                _make_node("end", "end"),
            ],
            edges=[
                _make_edge("e1", "start", "llm_1"),
                _make_edge("e2", "llm_1", "end"),
            ],
        )
        diff = workflow_diff(before, after)
        self.assertEqual(len(diff["addedEdges"]), 1)
        self.assertEqual(len(diff["removedEdgeIds"]), 0)

    def test_diff_detects_removed_edges(self):
        """应检测到删除边。"""
        before = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("end", "end"),
            ],
            edges=[_make_edge("e1", "start", "end")],
        )
        after = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("end", "end"),
            ],
            edges=[],
        )
        diff = workflow_diff(before, after)
        self.assertEqual(diff["removedEdgeIds"], ["e1"])

    def test_diff_detects_updated_nodes(self):
        """应检测到更新节点。"""
        before = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", title="旧名称"),
                _make_node("end", "end"),
            ],
            edges=[_make_edge("e1", "start", "end")],
        )
        after = _make_workflow(
            nodes=[
                _make_node("start", "start"),
                _make_node("llm_1", "llm", title="新名称"),
                _make_node("end", "end"),
            ],
            edges=[_make_edge("e1", "start", "end")],
        )
        diff = workflow_diff(before, after)
        self.assertEqual(len(diff["updatedNodes"]), 1)

    def test_diff_identical_workflows(self):
        """相同工作流不应有 diff。"""
        wf = _make_workflow(
            nodes=[_make_node("start", "start"), _make_node("end", "end")],
            edges=[_make_edge("e1", "start", "end")],
        )
        diff = workflow_diff(wf, wf)
        self.assertEqual(diff["addedNodes"], [])
        self.assertEqual(diff["removedNodeIds"], [])
        self.assertEqual(diff["addedEdges"], [])
        self.assertEqual(diff["removedEdgeIds"], [])
        self.assertEqual(diff["updatedNodes"], [])


# ── 输入校验测试 ────────────────────────────────────────────────

class ValidateInputsForBlockTest(unittest.TestCase):
    """节点配置输入校验回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.validation import validate_inputs_for_block
        cls.validate = staticmethod(validate_inputs_for_block)

    def test_valid_string_input_accepted(self):
        """有效的字符串类型输入应被接受。"""
        valid, errors = self.validate("llm", {"systemPrompt": "你是一个助手"}, "llm_1")
        self.assertIn("systemPrompt", valid)
        self.assertEqual(errors, [])

    def test_invalid_type_input_rejected(self):
        """类型不匹配的输入应被拒绝。"""
        # temperature 应为 number 类型
        valid, errors = self.validate("llm", {"temperature": "not_a_number"}, "llm_1")
        self.assertNotIn("temperature", valid)
        self.assertTrue(len(errors) > 0)

    def test_unknown_field_rejected(self):
        """未知字段应被拒绝（除了 loop/parallel 等特殊节点）。"""
        valid, errors = self.validate("llm", {"someRandomField": "value"}, "llm_1")
        self.assertNotIn("someRandomField", valid)
        self.assertTrue(len(errors) > 0)

    def test_unknown_node_type_passes_through(self):
        """未知节点类型应跳过校验，直接返回原始 inputs。"""
        valid, errors = self.validate("custom_type_xyz", {"any": "thing"}, "node_1")
        self.assertEqual(valid, {"any": "thing"})
        self.assertEqual(errors, [])

    def test_boolean_input_accepted(self):
        """布尔类型输入应被正确接受。"""
        valid, errors = self.validate("llm", {"contextEnabled": True}, "llm_1")
        self.assertIn("contextEnabled", valid)
        self.assertEqual(errors, [])

    def test_number_input_accepted(self):
        """数字类型输入应被正确接受。"""
        valid, errors = self.validate("llm", {"temperature": 0.7}, "llm_1")
        self.assertIn("temperature", valid)
        self.assertEqual(errors, [])

    def test_loop_node_allows_unknown_fields(self):
        """loop 节点应允许未知字段。"""
        valid, errors = self.validate("loop", {"custom_field": "value"}, "loop_1")
        self.assertIn("custom_field", valid)
        self.assertEqual(errors, [])

    def test_parallel_node_allows_unknown_fields(self):
        """parallel 节点应允许未知字段。"""
        valid, errors = self.validate("parallel", {"custom_field": "value"}, "parallel_1")
        self.assertIn("custom_field", valid)
        self.assertEqual(errors, [])


# ── Condition / Router Handle 校验测试 ──────────────────────────

class HandleValidationTest(unittest.TestCase):
    """条件分支/路由 handle 校验回归测试。"""

    def test_condition_if_handle_valid(self):
        """condition 节点的 if/true handle 应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_condition_handle

        config = {
            "ifElseConfig": {
                "_targetBranches": [
                    {"id": "true", "name": "IF"},
                    {"id": "false", "name": "ELSE"},
                ]
            }
        }
        result = validate_condition_handle("true", "cond_1", config)
        self.assertTrue(result["valid"])

    def test_condition_else_handle_valid(self):
        """condition 节点的 else/false handle 应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_condition_handle

        config = {
            "ifElseConfig": {
                "_targetBranches": [
                    {"id": "true", "name": "IF"},
                    {"id": "false", "name": "ELSE"},
                ]
            }
        }
        result = validate_condition_handle("false", "cond_1", config)
        self.assertTrue(result["valid"])

    def test_condition_custom_branch_handle_valid(self):
        """condition 节点自定义分支 handle 应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_condition_handle

        config = {
            "ifElseConfig": {
                "_targetBranches": [
                    {"id": "咨询", "name": "咨询"},
                    {"id": "投诉", "name": "投诉"},
                    {"id": "其他", "name": "其他"},
                ]
            }
        }
        result = validate_condition_handle("投诉", "cond_1", config)
        self.assertTrue(result["valid"])

    def test_condition_invalid_handle_rejected(self):
        """condition 节点无效 handle 应被拒绝。"""
        from app.core.agent.tools.edit_workflow.validation import validate_condition_handle

        config = {
            "ifElseConfig": {
                "_targetBranches": [
                    {"id": "true", "name": "IF"},
                    {"id": "false", "name": "ELSE"},
                ]
            }
        }
        result = validate_condition_handle("unknown_branch", "cond_1", config)
        self.assertFalse(result["valid"])

    def test_condition_no_branches_default_handles(self):
        """无分支定义的 condition 节点，true/false 默认合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_condition_handle

        result = validate_condition_handle("true", "cond_1", {})
        self.assertTrue(result["valid"])

    def test_router_source_handle_valid(self):
        """router 节点的 source handle 应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_source_handle_for_block

        result = validate_source_handle_for_block("source", "router", {"id": "router_1", "config": {}})
        self.assertTrue(result["valid"])

    def test_loop_handles_valid(self):
        """loop 节点的各种 handle 应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_source_handle_for_block

        for handle in ("loop-start-source", "loop-end-source", "item", "done"):
            result = validate_source_handle_for_block(handle, "loop", {"id": "loop_1", "config": {}})
            self.assertTrue(result["valid"], f"handle '{handle}' should be valid")

    def test_loop_invalid_handle_rejected(self):
        """loop 节点的无效 handle 应被拒绝。"""
        from app.core.agent.tools.edit_workflow.validation import validate_source_handle_for_block

        result = validate_source_handle_for_block("invalid_handle", "loop", {"id": "loop_1", "config": {}})
        self.assertFalse(result["valid"])

    def test_parallel_handles_valid(self):
        """parallel 节点的各种 handle 应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_source_handle_for_block

        for handle in ("parallel-start-source", "parallel-end-source", "source", "output"):
            result = validate_source_handle_for_block(handle, "parallel", {"id": "par_1", "config": {}})
            self.assertTrue(result["valid"], f"handle '{handle}' should be valid")

    def test_error_handle_always_valid(self):
        """error handle 在任何节点都应合法。"""
        from app.core.agent.tools.edit_workflow.validation import validate_source_handle_for_block

        result = validate_source_handle_for_block("error", "llm", {"id": "llm_1", "config": {}})
        self.assertTrue(result["valid"])

    def test_target_handle_validation(self):
        """target handle 校验。"""
        from app.core.agent.tools.edit_workflow.validation import validate_target_handle

        self.assertTrue(validate_target_handle("target")["valid"])
        self.assertFalse(validate_target_handle("invalid")["valid"])


# ── 操作冲突检测测试 ────────────────────────────────────────────

class OperationConflictDetectionTest(unittest.TestCase):
    """操作冲突检测回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.validation import _detect_operation_conflicts
        cls.detect = staticmethod(_detect_operation_conflicts)

    def _make_op(self, operation_type: str, block_id: str):
        """创建模拟操作对象。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        return EditWorkflowOperation(operation_type=operation_type, block_id=block_id)

    def test_no_conflicts_on_normal_operations(self):
        """正常操作不应有冲突。"""
        workflow = _make_workflow(
            nodes=[_make_node("start", "start"), _make_node("end", "end")],
            edges=[_make_edge("e1", "start", "end")],
        )
        ops = [self._make_op("add", "new_node")]
        conflicts = self.detect(ops, workflow)
        self.assertEqual(conflicts, [])

    def test_add_delete_same_block_conflict(self):
        """同一 block 同时 add 和 delete 应检测为冲突。"""
        workflow = _make_workflow()
        ops = [
            self._make_op("add", "conflict_block"),
            self._make_op("delete", "conflict_block"),
        ]
        conflicts = self.detect(ops, workflow)
        self.assertTrue(len(conflicts) > 0)
        self.assertTrue(any("add" in c.get("reason", "") and "delete" in c.get("reason", "") for c in conflicts))

    def test_edit_delete_same_block_conflict(self):
        """同一 block 同时 edit 和 delete 应检测为冲突。"""
        workflow = _make_workflow(
            nodes=[_make_node("existing", "llm")],
        )
        ops = [
            self._make_op("edit", "existing"),
            self._make_op("delete", "existing"),
        ]
        conflicts = self.detect(ops, workflow)
        self.assertTrue(len(conflicts) > 0)

    def test_duplicate_add_conflict(self):
        """同一 block 多次 add 应检测为冲突。"""
        workflow = _make_workflow()
        ops = [
            self._make_op("add", "dup_node"),
            self._make_op("add", "dup_node"),
        ]
        conflicts = self.detect(ops, workflow)
        self.assertTrue(len(conflicts) > 0)

    def test_delete_nonexistent_block_conflict(self):
        """删除不存在的 block 应检测为冲突。"""
        workflow = _make_workflow(
            nodes=[_make_node("start", "start")],
        )
        ops = [self._make_op("delete", "nonexistent")]
        conflicts = self.detect(ops, workflow)
        self.assertTrue(len(conflicts) > 0)

    def test_edit_nonexistent_block_conflict(self):
        """编辑不存在的 block 应检测为冲突。"""
        workflow = _make_workflow(
            nodes=[_make_node("start", "start")],
        )
        ops = [self._make_op("edit", "nonexistent")]
        conflicts = self.detect(ops, workflow)
        self.assertTrue(len(conflicts) > 0)

    def test_edit_existing_block_no_conflict(self):
        """编辑存在的 block 不应有冲突。"""
        workflow = _make_workflow(
            nodes=[_make_node("start", "start"), _make_node("llm_1", "llm")],
        )
        ops = [self._make_op("edit", "llm_1")]
        conflicts = self.detect(ops, workflow)
        self.assertEqual(conflicts, [])

    def test_delete_existing_block_no_conflict(self):
        """删除存在的 block 不应有冲突。"""
        workflow = _make_workflow(
            nodes=[_make_node("llm_1", "llm")],
        )
        ops = [self._make_op("delete", "llm_1")]
        conflicts = self.detect(ops, workflow)
        self.assertEqual(conflicts, [])


if __name__ == "__main__":
    unittest.main()
