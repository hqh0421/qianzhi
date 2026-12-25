"""Tests for the edit workflow engine: operations, ordering, and engine apply.

Coverage:
- _apply_operations: 编辑引擎完整流程（add/edit/delete/subflow + params.connections）
- _order_operations: 操作排序
- _handle_add: 创建节点
- _handle_edit: 编辑节点
- _handle_delete: 删除节点
- params.connections: 由代码转换为边
- DAG/schema/lint: 由引擎自动执行，不暴露模型操作
- _resolve_pending_connections: 延迟连线解析
- _create_block_from_params: 节点构建
- _create_validated_edge: 边创建与校验
- _add_connections_as_edges: connections 参数转边
- _resolve_source_handle: 源 handle 解析
- _normalize_block_ids: 非标准 ID 归一化
- _normalize_condition_config: 条件配置对齐
"""

import unittest

# ── 辅助函数 ────────────────────────────────────────────────────

def _make_base_workflow(wf_id: str = "wf_test") -> dict:
    """构建基础工作流（start → end）。"""
    return {
        "id": wf_id,
        "name": "测试工作流",
        "nodes": [
            {
                "id": "start", "type": "start", "title": "开始",
                "config": {"variables": [{"id": "query", "type": "paragraph", "label": "用户输入", "required": True}]},
                "position": {"x": 60, "y": 160}, "enabled": True, "outputs": {}, "data": {"category": "trigger"},
            },
            {
                "id": "end", "type": "end", "title": "结束",
                "config": {"outputs": [{"variable": "result", "value": "{{start.query}}"}]},
                "position": {"x": 540, "y": 160}, "enabled": True, "outputs": {}, "data": {"category": "output"},
            },
        ],
        "edges": [
            {"id": "e_start_end", "source": "start", "target": "end"},
        ],
    }


# ── 操作排序测试 ────────────────────────────────────────────────

class OperationOrderingTest(unittest.TestCase):
    """操作排序逻辑回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.engine import _order_operations
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        cls.order = staticmethod(_order_operations)
        cls.Op = EditWorkflowOperation

    def test_correct_order(self):
        """操作应按 delete → extract → add → edit → insert 排序。"""
        ops = [
            self.Op(operation_type="add", block_id="a"),
            self.Op(operation_type="delete", block_id="b"),
            self.Op(operation_type="edit", block_id="c"),
        ]
        ordered = self.order(ops)
        expected_order = ["delete", "add", "edit"]
        actual_order = [op.operation_type for op in ordered]
        self.assertEqual(actual_order, expected_order)


# ── Handle Add 测试 ─────────────────────────────────────────────

class HandleAddTest(unittest.TestCase):
    """_handle_add 操作回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.operations import _handle_add
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        cls.handle_add = staticmethod(_handle_add)
        cls.Op = EditWorkflowOperation

    def test_add_node_to_empty_workflow(self):
        """向空工作流添加节点。"""
        workflow = {"id": "wf_test", "nodes": [], "edges": []}
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="add",
            block_id="llm_1",
            params={"type": "llm", "name": "智能助手", "config": {"systemPrompt": "你好"}},
        )
        self.handle_add(workflow, op, ctx)
        self.assertEqual(len(workflow["nodes"]), 1)
        self.assertEqual(workflow["nodes"][0]["id"], "llm_1")
        self.assertEqual(workflow["nodes"][0]["type"], "llm")
        self.assertEqual(workflow["nodes"][0]["title"], "智能助手")

    def test_add_node_with_connections(self):
        """添加节点并声明 connections。"""
        workflow = _make_base_workflow()
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="add",
            block_id="llm_middle",
            params={
                "type": "llm",
                "name": "中间LLM",
                "connections": {"source": ["end"]},
            },
        )
        self.handle_add(workflow, op, ctx)
        # connections 应延迟到 pass 2 处理
        self.assertTrue(len(ctx["deferred_connections"]) > 0)
        self.assertEqual(ctx["deferred_connections"][0]["blockId"], "llm_middle")

    def test_duplicate_add_is_skipped_without_duplicate_node(self):
        from app.core.agent.tools.edit_workflow.engine import _apply_operations
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation

        workflow = {"id": "wf_test", "nodes": [], "edges": []}
        ops = [
            EditWorkflowOperation(operation_type="add", block_id="dup", params={"type": "llm", "name": "A"}),
            EditWorkflowOperation(operation_type="add", block_id="dup", params={"type": "llm", "name": "A again"}),
        ]
        result = _apply_operations(workflow, ops)

        assert [node["id"] for node in result["workflow"]["nodes"]].count("dup") == 1
        assert any(item["type"] == "duplicate_node" for item in result["skipped"])

    def test_add_node_missing_type_skipped(self):
        """缺少 type 参数的添加操作应被跳过。"""
        workflow = {"id": "wf_test", "nodes": [], "edges": []}
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="add",
            block_id="bad_node",
            params={"name": "无名节点"},
        )
        self.handle_add(workflow, op, ctx)
        self.assertEqual(len(workflow["nodes"]), 0)
        self.assertTrue(len(ctx["skipped_items"]) > 0)

    def test_add_node_missing_name_skipped(self):
        """缺少 name 参数的添加操作应被跳过。"""
        workflow = {"id": "wf_test", "nodes": [], "edges": []}
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="add",
            block_id="bad_node",
            params={"type": "llm"},
        )
        self.handle_add(workflow, op, ctx)
        self.assertEqual(len(workflow["nodes"]), 0)
        self.assertTrue(len(ctx["skipped_items"]) > 0)

    def test_add_node_email_alias_is_rejected_when_gmail_node_is_unavailable(self):
        """旧 email 别名不应绕过当前节点目录的可用性校验。"""
        workflow = {"id": "wf_test", "nodes": [], "edges": []}
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="add",
            block_id="email_1",
            params={"type": "email", "name": "邮件通知"},
        )
        self.handle_add(workflow, op, ctx)
        self.assertEqual(workflow["nodes"], [])
        self.assertTrue(any("gmail" in item.get("reason", "") for item in ctx["skipped_items"]))

    def test_add_node_invalid_type_skipped(self):
        """无效节点类型应被跳过。"""
        workflow = {"id": "wf_test", "nodes": [], "edges": []}
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="add",
            block_id="bad_node",
            params={"type": "nonexistent_type_xyz", "name": "无效节点"},
        )
        self.handle_add(workflow, op, ctx)
        self.assertEqual(len(workflow["nodes"]), 0)
        self.assertTrue(len(ctx["skipped_items"]) > 0)


# ── Handle Edit 测试 ────────────────────────────────────────────

class HandleEditTest(unittest.TestCase):
    """_handle_edit 操作回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.operations import _handle_edit
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        cls.handle_edit = staticmethod(_handle_edit)
        cls.Op = EditWorkflowOperation

    def test_edit_node_title(self):
        """编辑节点名称。"""
        workflow = _make_base_workflow()
        # 添加一个可编辑节点
        workflow["nodes"].append({
            "id": "llm_1", "type": "llm", "title": "旧名称",
            "config": {}, "position": {"x": 200, "y": 160}, "enabled": True,
            "outputs": {}, "data": {"category": "ai"},
        })
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="edit",
            block_id="llm_1",
            params={"name": "新名称"},
        )
        self.handle_edit(workflow, op, ctx)
        node = next(n for n in workflow["nodes"] if n["id"] == "llm_1")
        self.assertEqual(node["title"], "新名称")

    def test_edit_node_config_merge(self):
        """编辑节点配置（合并模式）。"""
        workflow = _make_base_workflow()
        workflow["nodes"].append({
            "id": "llm_1", "type": "llm", "title": "LLM",
            "config": {"systemPrompt": "原有提示词", "temperature": 0.7},
            "position": {"x": 200, "y": 160}, "enabled": True,
            "outputs": {}, "data": {"category": "ai"},
        })
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="edit",
            block_id="llm_1",
            params={"config": {"temperature": 0.3}},
        )
        self.handle_edit(workflow, op, ctx)
        node = next(n for n in workflow["nodes"] if n["id"] == "llm_1")
        # 默认 merge=True，应保留原有字段
        self.assertEqual(node["config"]["systemPrompt"], "原有提示词")
        self.assertEqual(node["config"]["temperature"], 0.3)

    def test_edit_nonexistent_node_skipped(self):
        """编辑不存在的节点应被跳过。"""
        workflow = _make_base_workflow()
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(
            operation_type="edit",
            block_id="nonexistent",
            params={"name": "新名称"},
        )
        self.handle_edit(workflow, op, ctx)
        self.assertTrue(len(ctx["skipped_items"]) > 0)


# ── Handle Delete 测试 ──────────────────────────────────────────

class HandleDeleteTest(unittest.TestCase):
    """_handle_delete 操作回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.operations import _handle_delete
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        cls.handle_delete = staticmethod(_handle_delete)
        cls.Op = EditWorkflowOperation

    def test_delete_node_and_edges(self):
        """删除节点及其关联边。"""
        workflow = _make_base_workflow()
        workflow["nodes"].append({
            "id": "llm_1", "type": "llm", "title": "待删除",
            "config": {}, "position": {"x": 200, "y": 160}, "enabled": True,
            "outputs": {}, "data": {"category": "ai"},
        })
        # 添加相关边
        workflow["edges"] = [
            {"id": "e1", "source": "start", "target": "llm_1"},
            {"id": "e2", "source": "llm_1", "target": "end"},
        ]
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(operation_type="delete", block_id="llm_1")
        self.handle_delete(workflow, op, ctx)

        node_ids = {n["id"] for n in workflow["nodes"]}
        self.assertNotIn("llm_1", node_ids)
        self.assertEqual(len(workflow["edges"]), 0)

    def test_delete_nonexistent_node_skipped(self):
        """删除不存在的节点应被跳过。"""
        workflow = _make_base_workflow()
        ctx = {"deferred_connections": [], "skipped_items": [], "validation_errors": []}
        op = self.Op(operation_type="delete", block_id="nonexistent")
        self.handle_delete(workflow, op, ctx)
        self.assertTrue(len(ctx["skipped_items"]) > 0)


# ── Engine Apply Operations 测试 ────────────────────────────────

class ApplyOperationsTest(unittest.TestCase):
    """_apply_operations 引擎完整流程回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.engine import _apply_operations
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        cls.apply = staticmethod(_apply_operations)
        cls.Op = EditWorkflowOperation

    def test_apply_add_node(self):
        """引擎应正确执行 add 操作。"""
        workflow = _make_base_workflow()
        ops = [
            self.Op(
                operation_type="add",
                block_id="llm_1",
                params={"type": "llm", "name": "智能助手", "config": {"systemPrompt": "你好"}},
            ),
        ]
        result = self.apply(workflow, ops)
        wf = result["workflow"]
        self.assertEqual(len(wf["nodes"]), 3)  # start + end + llm_1
        self.assertTrue(any(n["id"] == "llm_1" for n in wf["nodes"]))

    def test_apply_add_node_with_connection(self):
        """引擎应正确执行 add + connection。"""
        workflow = _make_base_workflow()
        ops = [
            self.Op(
                operation_type="add",
                block_id="llm_mid",
                params={
                    "type": "llm",
                    "name": "中间LLM",
                    "connections": {"source": ["end"]},
                },
            ),
        ]
        result = self.apply(workflow, ops)
        wf = result["workflow"]
        # 应创建新边
        self.assertTrue(any(
            e["source"] == "llm_mid" and e["target"] == "end"
            for e in wf["edges"]
        ))

    def test_apply_delete_node(self):
        """引擎应正确执行 delete 操作。"""
        workflow = _make_base_workflow()
        workflow["nodes"].append({
            "id": "llm_extra", "type": "llm", "title": "多余节点",
            "config": {}, "position": {"x": 200, "y": 160}, "enabled": True,
            "outputs": {}, "data": {"category": "ai"},
        })
        ops = [self.Op(operation_type="delete", block_id="llm_extra")]
        result = self.apply(workflow, ops)
        wf = result["workflow"]
        node_ids = {n["id"] for n in wf["nodes"]}
        self.assertNotIn("llm_extra", node_ids)

    def test_apply_edit_node(self):
        """引擎应正确执行 edit 操作。"""
        workflow = _make_base_workflow()
        ops = [
            self.Op(
                operation_type="edit",
                block_id="start",
                params={"name": "新开始"},
            ),
        ]
        result = self.apply(workflow, ops)
        wf = result["workflow"]
        start_node = next(n for n in wf["nodes"] if n["id"] == "start")
        self.assertEqual(start_node["title"], "新开始")

    def test_apply_multiple_operations_in_order(self):
        """引擎应按正确顺序执行多个操作。"""
        workflow = _make_base_workflow()
        ops = [
            # 先添加节点
            self.Op(operation_type="edit", block_id="start", params={"connections": {"source": ["llm_a"]}}),
            self.Op(
                operation_type="add",
                block_id="llm_a",
                params={"type": "llm", "name": "节点A", "connections": {"source": ["llm_b"]}},
            ),
            self.Op(
                operation_type="add",
                block_id="llm_b",
                params={"type": "llm", "name": "节点B", "connections": {"source": ["end"]}},
            ),
        ]
        result = self.apply(workflow, ops)
        wf = result["workflow"]
        self.assertEqual(len(wf["nodes"]), 4)  # start + end + llm_a + llm_b
        # 验证完整链路 start → llm_a → llm_b → end
        self.assertTrue(any(e["source"] == "start" and e["target"] == "llm_a" for e in wf["edges"]))
        self.assertTrue(any(e["source"] == "llm_a" and e["target"] == "llm_b" for e in wf["edges"]))
        self.assertTrue(any(e["source"] == "llm_b" and e["target"] == "end" for e in wf["edges"]))

    def test_apply_returns_diff(self):
        """引擎应返回 diff 信息。"""
        workflow = _make_base_workflow()
        ops = [
            self.Op(operation_type="add", block_id="new_llm", params={"type": "llm", "name": "新节点"}),
        ]
        result = self.apply(workflow, ops)
        self.assertIn("diff", result)
        self.assertIn("addedNodes", result["diff"])

    def test_apply_returns_lint(self):
        """引擎应返回 lint 信息。"""
        workflow = _make_base_workflow()
        ops = [
            self.Op(operation_type="add", block_id="orphan", params={"type": "llm", "name": "孤儿节点"}),
        ]
        result = self.apply(workflow, ops)
        self.assertIn("lint", result)
        self.assertIn("hasIssues", result["lint"])

    def test_apply_detects_conflicts(self):
        """引擎应检测操作冲突。"""
        workflow = _make_base_workflow()
        ops = [
            self.Op(operation_type="add", block_id="dup", params={"type": "llm", "name": "节点1"}),
            self.Op(operation_type="delete", block_id="dup"),
        ]
        result = self.apply(workflow, ops)
        self.assertTrue(len(result["operationConflicts"]) > 0)

    def test_apply_handles_invalid_block_id_in_params(self):
        """引擎应处理 params 中引用无效节点的情况。"""
        workflow = _make_base_workflow()
        ops = [self.Op(operation_type="edit", block_id="start", params={"connections": {"source": ["nonexistent"]}})]
        result = self.apply(workflow, ops)
        # 不应崩溃，应产生 skipped 项
        self.assertIn("skipped", result)

    def test_apply_empty_operations(self):
        """空操作列表应正常返回当前工作流。"""
        workflow = _make_base_workflow()
        result = self.apply(workflow, [])
        wf = result["workflow"]
        self.assertEqual(len(wf["nodes"]), 2)
        self.assertEqual(len(wf["edges"]), 1)


# ── Block ID Normalization 测试 ─────────────────────────────────

class NormalizeBlockIdsTest(unittest.TestCase):
    """非标准 ID 归一化回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.builders import _normalize_block_ids
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        cls.normalize = staticmethod(_normalize_block_ids)
        cls.Op = EditWorkflowOperation

    def test_normalize_non_uuid_block_id(self):
        """非 UUID 的 block_id 应被替换为内部 ID。"""
        ops = [self.Op(operation_type="add", block_id="my_custom_node", params={"type": "llm", "name": "节点"})]
        normalized, mapping = self.normalize(ops, "wf_test")
        self.assertNotEqual(normalized[0].block_id, "my_custom_node")
        self.assertIn("my_custom_node", mapping)

    def test_preserve_node_type_names(self):
        """节点类型名（如 translate/llm）不应被归一化替换。"""
        ops = [self.Op(operation_type="add", block_id="translate", params={"type": "translate", "name": "翻译"})]
        normalized, mapping = self.normalize(ops, "wf_test")
        self.assertEqual(normalized[0].block_id, "translate")
        self.assertEqual(mapping, {})

    def test_preserve_uuid_block_ids(self):
        """已是 UUID 的 block_id 不应被替换。"""
        uuid_id = "12345678-1234-1234-1234-123456789abc"
        ops = [self.Op(operation_type="edit", block_id=uuid_id, params={"name": "改名"})]
        normalized, mapping = self.normalize(ops, "wf_test")
        self.assertEqual(normalized[0].block_id, uuid_id)
        self.assertEqual(mapping, {})

    def test_update_references_in_params(self):
        """params 中对旧 ID 的引用应被更新。"""
        ops = [
            self.Op(
                operation_type="add",
                block_id="node_a",
                params={"type": "llm", "name": "节点A", "connections": {"source": ["node_b"]}},
            ),
            self.Op(operation_type="add", block_id="node_b", params={"type": "llm", "name": "节点B"}),
        ]
        normalized, mapping = self.normalize(ops, "wf_test")
        # params.connections 中的节点引用应被更新
        self.assertEqual(normalized[0].params["connections"]["source"], [mapping["node_b"]])


# ── Condition Config Normalization 测试 ─────────────────────────

class NormalizeConditionConfigTest(unittest.TestCase):
    """条件配置对齐回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.builders import _normalize_condition_config
        cls.normalize = staticmethod(_normalize_condition_config)

    def test_align_case_ids_with_target_branches(self):
        """case_id 应与 _targetBranches ID 按位置对齐。"""
        config = {
            "ifElseConfig": {
                "_targetBranches": [
                    {"id": "branch_consult", "name": "咨询"},
                    {"id": "branch_complaint", "name": "投诉"},
                    {"id": "branch_other", "name": "其他"},
                ],
                "cases": [
                    {"case_id": "true", "conditions": []},
                    {"case_id": "false", "conditions": []},
                ],
            }
        }
        self.normalize(config)
        cases = config["ifElseConfig"]["cases"]
        # 第 0 个 case 应对齐到 branch_consult
        self.assertEqual(cases[0]["case_id"], "branch_consult")
        # 第 1 个 case 应对齐到 branch_complaint
        self.assertEqual(cases[1]["case_id"], "branch_complaint")

    def test_already_aligned_no_change(self):
        """已对齐的 case_id 不应被修改。"""
        config = {
            "ifElseConfig": {
                "_targetBranches": [
                    {"id": "true", "name": "IF"},
                    {"id": "false", "name": "ELSE"},
                ],
                "cases": [
                    {"case_id": "true", "conditions": []},
                    {"case_id": "false", "conditions": []},
                ],
            }
        }
        self.normalize(config)
        self.assertEqual(config["ifElseConfig"]["cases"][0]["case_id"], "true")
        self.assertEqual(config["ifElseConfig"]["cases"][1]["case_id"], "false")

    def test_no_target_branches_no_change(self):
        """无 _targetBranches 时不应报错。"""
        config = {"ifElseConfig": {"cases": [{"case_id": "true"}]}}
        self.normalize(config)  # 不应抛出异常

    def test_no_cases_no_change(self):
        """无 cases 时不应报错。"""
        config = {"ifElseConfig": {"_targetBranches": [{"id": "true"}]}}
        self.normalize(config)  # 不应抛出异常

    def test_no_if_else_config_no_change(self):
        """无 ifElseConfig 时不应报错。"""
        config = {"someOtherField": "value"}
        self.normalize(config)  # 不应抛出异常


if __name__ == "__main__":
    unittest.main()
