"""Regression tests for generation/edit workflow selection.

Coverage:
- _prepare_generation_workflow: 新建 vs 复用已有工作流
- _build_generation_agent_request: 参数透传
- create_blank_workflow: 空白工作流结构验证
"""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.api.v1 import workflow_generate_stream
from app.schemas.workflow import WorkflowGenerateRequest


class WorkflowGenerationBaselineTest(unittest.TestCase):
    """工作流生成/编辑选择逻辑回归测试。"""

    def test_generation_with_workflow_id_reuses_existing_state(self):
        """带 workflowId 的请求应复用已有工作流，不创建新工作流。"""
        existing = {
            "id": "wf_existing",
            "nodes": [{"id": "start"}, {"id": "end"}],
            "edges": [{"source": "start", "target": "end"}],
        }
        persisted: list[dict] = []

        async def get_workflow(_session, workflow_id):
            self.assertEqual(workflow_id, "wf_existing")
            return existing

        async def save_workflow(_session, workflow):
            persisted.append(workflow)
            return workflow

        with (
            patch.object(workflow_generate_stream.workflow_service, "get_workflow_db", get_workflow),
            patch.object(workflow_generate_stream.workflow_service, "save_workflow_db", save_workflow),
        ):
            workflow, reused = asyncio.run(
                workflow_generate_stream._prepare_generation_workflow(
                    object(), WorkflowGenerateRequest(prompt="修改现有工作流", workflowId="wf_existing")
                )
            )

        self.assertTrue(reused)
        self.assertIs(workflow, existing)
        self.assertEqual(workflow["edges"], [{"source": "start", "target": "end"}])
        self.assertEqual(persisted, [])

    def test_generation_without_workflow_id_creates_and_persists_blank_workflow(self):
        """不带 workflowId 的请求应创建并持久化新空白工作流。"""
        blank = {"id": "wf_new", "nodes": [], "edges": []}
        persisted: list[dict] = []

        def create_blank(prompt):
            self.assertEqual(prompt, "创建工作流")
            return blank

        async def save_workflow(_session, workflow):
            persisted.append(workflow)
            return workflow

        with (
            patch.object(workflow_generate_stream.workflow_service, "create_blank_workflow", create_blank),
            patch.object(workflow_generate_stream.workflow_service, "save_workflow_db", save_workflow),
        ):
            workflow, reused = asyncio.run(
                workflow_generate_stream._prepare_generation_workflow(
                    object(), WorkflowGenerateRequest(prompt="创建工作流")
                )
            )

        self.assertFalse(reused)
        self.assertIs(workflow, blank)
        self.assertEqual(persisted, [blank])

    def test_generation_preserves_apply_preview_and_step_policy(self):
        """apply/dryRun/maxSteps 参数应正确透传到 AgentChatRequest。"""
        body = WorkflowGenerateRequest(
            prompt="先生成预览",
            apply=False,
            dryRun=True,
            maxSteps=11,
        )

        request = workflow_generate_stream._build_generation_agent_request(body, "wf_new")

        self.assertEqual(request.workflow_id, "wf_new")
        self.assertFalse(request.apply)
        self.assertTrue(request.dry_run)
        self.assertEqual(request.max_steps, 11)

    def test_blank_workflow_defaults_to_manual_review(self):
        """空白工作流默认启用人工审核（manualReviewRequired: True）。"""
        workflow = workflow_generate_stream.workflow_service.create_blank_workflow("创建任务")

        self.assertEqual(workflow["settings"], {"manualReviewRequired": True})

    def test_blank_workflow_structure_is_valid(self):
        """空白工作流应包含 start + end 两个节点和一条连线。"""
        workflow = workflow_generate_stream.workflow_service.create_blank_workflow("测试工作流")

        # 验证基本结构
        self.assertIn("id", workflow)
        self.assertTrue(workflow["id"].startswith("wf_"))
        self.assertEqual(len(workflow["nodes"]), 2)
        self.assertEqual(len(workflow["edges"]), 1)

        # 验证节点类型
        node_types = {n["type"] for n in workflow["nodes"]}
        self.assertEqual(node_types, {"start", "end"})

        # 验证连线
        edge = workflow["edges"][0]
        self.assertEqual(edge["source"], "start")
        self.assertEqual(edge["target"], "end")

    def test_blank_workflow_has_unique_ids(self):
        """每次创建空白工作流应生成不同的 ID。"""
        wf1 = workflow_generate_stream.workflow_service.create_blank_workflow("任务A")
        wf2 = workflow_generate_stream.workflow_service.create_blank_workflow("任务B")

        self.assertNotEqual(wf1["id"], wf2["id"])

    def test_blank_workflow_name_inferred_from_prompt(self):
        """空白工作流名称应从 prompt 推断。"""
        workflow = workflow_generate_stream.workflow_service.create_blank_workflow("创建一个销售线索跟进流程")

        self.assertIn("name", workflow)
        self.assertTrue(len(workflow["name"]) > 0)

    def test_blank_workflow_start_node_has_query_variable(self):
        """空白工作流 start 节点应包含 query 输入变量。"""
        workflow = workflow_generate_stream.workflow_service.create_blank_workflow("测试")

        start_node = next(n for n in workflow["nodes"] if n["type"] == "start")
        variables = start_node.get("config", {}).get("variables", [])
        self.assertTrue(any(v.get("id") == "query" for v in variables))

    def test_blank_workflow_end_node_references_start_output(self):
        """空白工作流 end 节点应引用 start.query。"""
        workflow = workflow_generate_stream.workflow_service.create_blank_workflow("测试")

        end_node = next(n for n in workflow["nodes"] if n["type"] == "end")
        outputs = end_node.get("config", {}).get("outputs", [])
        self.assertTrue(
            any(
                o.get("value") == "{{start.query}}"
                for o in outputs
            )
        )

    def test_generation_workflow_not_found_raises_error(self):
        """请求不存在的工作流 ID 应抛出 ValueError。"""
        async def get_workflow(_session, workflow_id):
            return None

        with patch.object(workflow_generate_stream.workflow_service, "get_workflow_db", get_workflow):
            with self.assertRaises(ValueError) as ctx:
                asyncio.run(
                    workflow_generate_stream._prepare_generation_workflow(
                        object(), WorkflowGenerateRequest(prompt="修改不存在的工作流", workflowId="wf_not_exist")
                    )
                )
            self.assertIn("不存在", str(ctx.exception))

    def test_build_agent_request_defaults_surface_to_workflow_copilot(self):
        """AgentChatRequest 的 surface 应默认为 workflow_copilot。"""
        body = WorkflowGenerateRequest(prompt="生成工作流")
        request = workflow_generate_stream._build_generation_agent_request(body, "wf_test")

        self.assertEqual(request.surface, "workflow_copilot")

    def test_build_agent_request_default_apply_is_true(self):
        """默认 apply 应为 True。"""
        body = WorkflowGenerateRequest(prompt="生成工作流")
        request = workflow_generate_stream._build_generation_agent_request(body, "wf_test")

        self.assertTrue(request.apply)

    def test_build_agent_request_default_max_steps_is_5(self):
        """默认 maxSteps 应为 5。"""
        body = WorkflowGenerateRequest(prompt="生成工作流")
        request = workflow_generate_stream._build_generation_agent_request(body, "wf_test")

        self.assertEqual(request.max_steps, 5)

    def test_sse_event_format_is_valid(self):
        """SSE 事件格式验证。"""
        event = workflow_generate_stream._sse_event("test_type", {"key": "value"})

        self.assertTrue(event.startswith("data: "))
        self.assertIn('"type"', event)
        self.assertIn('"data"', event)
        self.assertIn("test_type", event)

    def test_activity_has_all_required_fields(self):
        """Activity 事件应包含所有必要字段。"""
        activity = workflow_generate_stream._activity(
            title="测试操作",
            detail="详细描述",
            kind="success",
            step_id="step_1",
        )

        self.assertIn("title", activity)
        self.assertIn("detail", activity)
        self.assertIn("kind", activity)
        self.assertIn("stepId", activity)
        self.assertIn("timestamp", activity)

    def test_split_into_chunks_preserves_content(self):
        """文本分块应保留完整内容。"""
        text = "这是一个测试文本。用于验证分块逻辑。"
        chunks = workflow_generate_stream._split_into_chunks(text)
        combined = "".join(chunks)
        self.assertEqual(combined, text)

    def test_split_into_chunks_empty_text(self):
        """空文本分块应返回包含空字符串的列表。"""
        chunks = workflow_generate_stream._split_into_chunks("")
        self.assertEqual(len(chunks), 1)

    def test_split_into_chunks_short_text(self):
        """短文本不应被过度分块。"""
        text = "你好"
        chunks = workflow_generate_stream._split_into_chunks(text, chunk_size=100)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0], "你好")


if __name__ == "__main__":
    unittest.main()
