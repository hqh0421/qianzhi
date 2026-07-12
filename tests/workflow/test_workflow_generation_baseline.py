"""Regression tests for generation/edit workflow selection."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.api.v1 import workflow_generate_stream
from app.schemas.workflow import WorkflowGenerateRequest


class WorkflowGenerationBaselineTest(unittest.TestCase):
    def test_generation_with_workflow_id_reuses_existing_state(self):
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
        workflow = workflow_generate_stream.workflow_service.create_blank_workflow("创建任务")

        self.assertEqual(workflow["settings"], {"manualReviewRequired": True})


if __name__ == "__main__":
    unittest.main()
