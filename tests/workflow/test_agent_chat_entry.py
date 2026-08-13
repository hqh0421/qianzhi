"""Tests for agent chat entry and branch resolution.

Coverage:
- resolve_agent_branch: surface 路由到正确的 AgentBranch
- AgentChatRequest schema: 参数校验和默认值
- EditWorkflowOperation schema: 操作类型校验
- _coerce_operations: LLM 非标格式兼容解析
- EditWorkflowInput schema: operations 校验
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))


# ── Agent Branch 路由测试 ──────────────────────────────────────

class AgentBranchResolutionTest(unittest.TestCase):
    """Agent 分支路由回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.services.agent_branch_resolver import resolve_agent_branch
        cls.resolve = staticmethod(resolve_agent_branch)

    def test_workflow_copilot_requires_workflow_id(self):
        """workflow_copilot surface 需要 workflowId。"""
        with self.assertRaises(ValueError) as ctx:
            self.resolve(surface="workflow_copilot", workflow_id=None, workspace_id=None)
        self.assertIn("workflowId", str(ctx.exception))

    def test_workflow_copilot_returns_correct_branch(self):
        """workflow_copilot 应返回 scope_type='workflow'。"""
        branch = self.resolve(surface="workflow_copilot", workflow_id="wf_123", workspace_id=None)
        self.assertEqual(branch.surface, "workflow_copilot")
        self.assertEqual(branch.scope_type, "workflow")
        self.assertEqual(branch.scope_id, "wf_123")
        self.assertEqual(branch.workflow_id, "wf_123")

    def test_workspace_agent_requires_workspace_id(self):
        """workspace_agent surface 需要 workspaceId。"""
        with self.assertRaises(ValueError) as ctx:
            self.resolve(surface="workspace_agent", workflow_id=None, workspace_id=None)
        self.assertIn("workspaceId", str(ctx.exception))

    def test_workspace_agent_returns_correct_branch(self):
        """workspace_agent 应返回 scope_type='workspace'。"""
        branch = self.resolve(surface="workspace_agent", workflow_id=None, workspace_id="ws_456")
        self.assertEqual(branch.surface, "workspace_agent")
        self.assertEqual(branch.scope_type, "workspace")
        self.assertEqual(branch.scope_id, "ws_456")
        self.assertEqual(branch.workspace_id, "ws_456")

    def test_knowledge_agent_requires_workspace_id(self):
        """knowledge_agent surface 需要 workspaceId。"""
        with self.assertRaises(ValueError) as ctx:
            self.resolve(surface="knowledge_agent", workflow_id=None, workspace_id=None)
        self.assertIn("workspaceId", str(ctx.exception))

    def test_file_agent_without_workspace_uses_global(self):
        """file_agent 无 workspace 时使用 global scope。"""
        branch = self.resolve(surface="file_agent", workflow_id=None, workspace_id=None)
        self.assertEqual(branch.surface, "file_agent")
        self.assertEqual(branch.scope_type, "global")

    def test_file_agent_with_workspace_uses_workspace_scope(self):
        """file_agent 有 workspace 时使用 workspace scope。"""
        branch = self.resolve(surface="file_agent", workflow_id=None, workspace_id="ws_789")
        self.assertEqual(branch.surface, "file_agent")
        self.assertEqual(branch.scope_type, "workspace")
        self.assertEqual(branch.scope_id, "ws_789")

    def test_unknown_surface_defaults_to_workspace_or_global(self):
        """未知 surface 应有默认行为（workspace 或 global）。"""
        branch = self.resolve(surface="unknown_surface", workflow_id=None, workspace_id=None)
        self.assertEqual(branch.scope_type, "global")

    def test_unknown_surface_with_workspace(self):
        """未知 surface 带 workspace 时应使用 workspace scope。"""
        branch = self.resolve(surface="unknown_surface", workflow_id=None, workspace_id="ws_abc")
        self.assertEqual(branch.scope_type, "workspace")
        self.assertEqual(branch.scope_id, "ws_abc")


# ── AgentChatRequest Schema 测试 ────────────────────────────────

class AgentChatRequestSchemaTest(unittest.TestCase):
    """AgentChatRequest schema 校验回归测试。"""

    def test_valid_request_with_minimal_fields(self):
        """最小字段的请求应校验通过。"""
        from app.schemas.agent_chat import AgentChatRequest

        req = AgentChatRequest(prompt="你好")
        self.assertEqual(req.prompt, "你好")
        self.assertEqual(req.surface, "workflow_copilot")
        self.assertTrue(req.apply)
        self.assertFalse(req.dry_run)
        self.assertEqual(req.max_steps, 5)

    def test_prompt_is_required(self):
        """prompt 字段为必填。"""
        from app.schemas.agent_chat import AgentChatRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            AgentChatRequest()

    def test_prompt_min_length(self):
        """prompt 最小长度为 1。"""
        from app.schemas.agent_chat import AgentChatRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            AgentChatRequest(prompt="")

    def test_prompt_max_length(self):
        """prompt 最大长度为 5000。"""
        from app.schemas.agent_chat import AgentChatRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            AgentChatRequest(prompt="x" * 5001)

    def test_max_steps_range(self):
        """maxSteps 应在 1-20 范围内。"""
        from app.schemas.agent_chat import AgentChatRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            AgentChatRequest(prompt="test", maxSteps=0)

        with self.assertRaises(ValidationError):
            AgentChatRequest(prompt="test", maxSteps=21)

    def test_workflow_id_alias(self):
        """workflowId 别名应正确映射。"""
        from app.schemas.agent_chat import AgentChatRequest

        req = AgentChatRequest(prompt="test", workflowId="wf_test")
        self.assertEqual(req.workflow_id, "wf_test")

    def test_dry_run_alias(self):
        """dryRun 别名应正确映射。"""
        from app.schemas.agent_chat import AgentChatRequest

        req = AgentChatRequest(prompt="test", dryRun=True)
        self.assertTrue(req.dry_run)

    def test_conversation_id_alias(self):
        """conversationId 别名应正确映射。"""
        from app.schemas.agent_chat import AgentChatRequest

        req = AgentChatRequest(prompt="test", conversationId="conv_123")
        self.assertEqual(req.conversation_id, "conv_123")


# ── WorkflowGenerateRequest Schema 测试 ─────────────────────────

class WorkflowGenerateRequestSchemaTest(unittest.TestCase):
    """WorkflowGenerateRequest schema 校验回归测试。"""

    def test_valid_request_with_minimal_fields(self):
        """最小字段的请求应校验通过。"""
        from app.schemas.workflow import WorkflowGenerateRequest

        req = WorkflowGenerateRequest(prompt="创建工作流")
        self.assertEqual(req.prompt, "创建工作流")
        self.assertIsNone(req.workflow_id)
        self.assertTrue(req.apply)
        self.assertFalse(req.dry_run)
        self.assertEqual(req.max_steps, 5)

    def test_workflow_id_alias(self):
        """workflowId 别名应正确映射。"""
        from app.schemas.workflow import WorkflowGenerateRequest

        req = WorkflowGenerateRequest(prompt="编辑", workflowId="wf_existing")
        self.assertEqual(req.workflow_id, "wf_existing")

    def test_dry_run_alias(self):
        """dryRun 别名应正确映射。"""
        from app.schemas.workflow import WorkflowGenerateRequest

        req = WorkflowGenerateRequest(prompt="预览", dryRun=True)
        self.assertTrue(req.dry_run)

    def test_max_steps_alias(self):
        """maxSteps 别名应正确映射。"""
        from app.schemas.workflow import WorkflowGenerateRequest

        req = WorkflowGenerateRequest(prompt="test", maxSteps=10)
        self.assertEqual(req.max_steps, 10)

    def test_prompt_required(self):
        """prompt 字段为必填。"""
        from app.schemas.workflow import WorkflowGenerateRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            WorkflowGenerateRequest()

    def test_conversation_id_alias(self):
        """conversationId 别名应正确映射。"""
        from app.schemas.workflow import WorkflowGenerateRequest

        req = WorkflowGenerateRequest(prompt="test", conversationId="conv_456")
        self.assertEqual(req.conversation_id, "conv_456")


# ── EditWorkflowOperation Schema 测试 ───────────────────────────

class EditWorkflowOperationSchemaTest(unittest.TestCase):
    """EditWorkflowOperation schema 校验回归测试。"""

    def test_valid_operation_types_accepted(self):
        """所有有效操作类型应被接受。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation

        valid_types = {"add", "edit", "delete", "insert_into_subflow", "extract_from_subflow"}
        for op_type in valid_types:
            op = EditWorkflowOperation(operation_type=op_type, block_id="test_block")
            self.assertEqual(op.operation_type, op_type, f"Failed for type: {op_type}")

    def test_invalid_operation_type_rejected(self):
        """无效操作类型应被拒绝。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            EditWorkflowOperation(operation_type="invalid_type", block_id="test")

    def test_model_cannot_call_connection_or_validation_operations(self):
        """Sim 对齐：连线和校验没有独立模型操作。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        from pydantic import ValidationError

        for operation_type in ("connect", "disconnect", "validate"):
            with self.assertRaises(ValidationError):
                EditWorkflowOperation(operation_type=operation_type, block_id="test")

    def test_flat_tool_schema_hides_connection_and_validation_operations(self):
        from app.core.agent.tools.edit_workflow.schemas import EDIT_WORKFLOW_FLAT_SCHEMA

        operation_enum = EDIT_WORKFLOW_FLAT_SCHEMA["properties"]["operations"]["items"]["properties"]["operation_type"]["enum"]
        self.assertNotIn("connect", operation_enum)
        self.assertNotIn("disconnect", operation_enum)
        self.assertNotIn("validate", operation_enum)

    def test_block_id_required(self):
        """block_id 为必填字段。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            EditWorkflowOperation(operation_type="add")

    def test_params_optional(self):
        """params 为可选字段。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation

        op = EditWorkflowOperation(operation_type="delete", block_id="node_to_delete")
        self.assertIsNone(op.params)

    def test_params_with_config(self):
        """params 可包含 config。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation

        op = EditWorkflowOperation(
            operation_type="add",
            block_id="new_llm",
            params={"type": "llm", "name": "智能助手", "config": {"systemPrompt": "你好"}},
        )
        self.assertEqual(op.params["type"], "llm")
        self.assertEqual(op.params["name"], "智能助手")

    def test_params_with_connections(self):
        """params 可包含 connections。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation

        op = EditWorkflowOperation(
            operation_type="edit",
            block_id="start",
            params={"connections": {"source": ["llm_1"]}},
        )
        self.assertEqual(op.params["connections"]["source"], ["llm_1"])


# ── _coerce_operations LLM 格式兼容解析测试 ─────────────────────

class CoerceOperationsTest(unittest.TestCase):
    """LLM 非标 operations 格式兼容解析回归测试。"""

    @classmethod
    def setUpClass(cls):
        from app.core.agent.tools.edit_workflow.executor import _coerce_operations
        cls.coerce = staticmethod(_coerce_operations)

    def test_standard_format(self):
        """标准格式应正确解析。"""
        raw = [
            {"operation_type": "add", "block_id": "node_1", "params": {"type": "llm", "name": "助手"}},
        ]
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["operation_type"], "add")
        self.assertEqual(result[0]["block_id"], "node_1")

    def test_json_string_format(self):
        """JSON 字符串格式应正确解析。"""
        raw = '[{"operation_type": "add", "block_id": "node_1"}]'
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["operation_type"], "add")

    def test_camelcase_alias(self):
        """camelCase 别名应正确映射。"""
        raw = [
            {"operationType": "edit", "blockId": "node_2", "params": {"config": {"temperature": 0.5}}},
        ]
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["operation_type"], "edit")
        self.assertEqual(result[0]["block_id"], "node_2")

    def test_short_alias_op_and_id(self):
        """缩写别名应正确映射。"""
        raw = [
            {"op": "delete", "id": "node_to_delete"},
        ]
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["operation_type"], "delete")
        self.assertEqual(result[0]["block_id"], "node_to_delete")

    def test_operation_type_value_aliases(self):
        """操作类型值别名应正确映射。"""
        test_cases = {
            "create": "add",
            "insert": "add",
            "update": "edit",
            "modify": "edit",
            "remove": "delete",
        }
        for alias, expected in test_cases.items():
            raw = [{"operation_type": alias, "block_id": "test"}]
            result = self.coerce(raw)
            self.assertEqual(result[0]["operation_type"], expected, f"Alias '{alias}' should map to '{expected}'")

    def test_flat_config_to_params(self):
        """扁平 config 字段应提取到 params.config。"""
        raw = [
            {
                "operation_type": "add",
                "block_id": "node_3",
                "type": "llm",
                "name": "助手",
                "config": {"systemPrompt": "你是一个助手"},
            },
        ]
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertIn("params", result[0])
        self.assertEqual(result[0]["params"]["type"], "llm")
        self.assertEqual(result[0]["params"]["name"], "助手")

    def test_flat_inputs_to_params_config(self):
        """扁平 inputs 字段应提取到 params.config。"""
        raw = [
            {
                "operation_type": "edit",
                "block_id": "node_4",
                "inputs": {"temperature": 0.3},
            },
        ]
        result = self.coerce(raw)
        self.assertEqual(result[0]["params"]["config"], {"temperature": 0.3})

    def test_wrapped_in_operations_key(self):
        """包装在 operations 键下应正确解包。"""
        raw = {
            "operations": [
                {"operation_type": "add", "block_id": "node_5"},
            ],
        }
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)

    def test_single_object_wrapped_in_array(self):
        """单个对象应自动包装为数组。"""
        raw = {"operation_type": "delete", "block_id": "node_6"}
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["operation_type"], "delete")

    def test_empty_list(self):
        """空列表应返回空列表。"""
        result = self.coerce([])
        self.assertEqual(result, [])

    def test_extra_fields_removed(self):
        """无关字段应被清理。"""
        raw = [
            {
                "operation_type": "add",
                "block_id": "node_7",
                "extra_field": "should_be_removed",
                "another_extra": 123,
            },
        ]
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertNotIn("extra_field", result[0])
        self.assertNotIn("another_extra", result[0])
        self.assertEqual(set(result[0].keys()), {"operation_type", "block_id"})

    def test_trailing_comma_json_fix(self):
        """尾部逗号 JSON 应能容错解析。"""
        raw = '[{"operation_type": "add", "block_id": "node_8",}]'
        result = self.coerce(raw)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["operation_type"], "add")

    def test_connections_in_params(self):
        """params 中的 connections 应正确保留。"""
        raw = [
            {
                "operation_type": "edit",
                "block_id": "start",
                "params": {
                    "connections": {"source": ["llm_1", "llm_2"]},
                },
            },
        ]
        result = self.coerce(raw)
        self.assertEqual(result[0]["params"]["connections"]["source"], ["llm_1", "llm_2"])


# ── EditWorkflowInput Schema 测试 ───────────────────────────────

class EditWorkflowInputSchemaTest(unittest.TestCase):
    """EditWorkflowInput schema 校验回归测试。"""

    def test_valid_input(self):
        """有效输入应通过校验。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowInput

        inp = EditWorkflowInput(
            workflow_id="wf_test",
            operations=[
                {"operation_type": "add", "block_id": "new_node", "params": {"type": "llm", "name": "助手"}},
            ],
        )
        self.assertEqual(inp.workflow_id, "wf_test")
        self.assertEqual(len(inp.operations), 1)
        self.assertFalse(inp.dry_run)

    def test_operations_required(self):
        """operations 字段为必填。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowInput
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            EditWorkflowInput(workflow_id="wf_test")

    def test_dry_run_default(self):
        """dryRun 默认为 False。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowInput

        inp = EditWorkflowInput(
            workflow_id="wf_test",
            operations=[{"operation_type": "edit", "block_id": "start", "params": {}}],
        )
        self.assertFalse(inp.dry_run)

    def test_auto_coerce_operations(self):
        """operations 应自动进行格式兼容转换。"""
        from app.core.agent.tools.edit_workflow.schemas import EditWorkflowInput

        inp = EditWorkflowInput(
            workflow_id="wf_test",
            operations=[{"op": "add", "id": "new_node", "type": "llm", "name": "助手"}],
        )
        self.assertEqual(inp.operations[0].operation_type, "add")
        self.assertEqual(inp.operations[0].block_id, "new_node")


if __name__ == "__main__":
    unittest.main()
