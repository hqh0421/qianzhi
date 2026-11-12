"""Real PostgreSQL IDOR matrix; opt in with QIANZHI_RUN_INTEGRATION_TESTS=1."""

import asyncio
import hashlib
import os
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.conversation import _require_workspace_workflow
from app.api.v1.identity import WorkspaceContext, list_invitations, revoke_invitation
from app.config import settings
from app.core.agent.subagent import _auto_validate_workflow
from app.core.agent.tools.registry import create_default_agent_tool_registry
from app.core.file_system.service import FileService
from app.core.workflow import load_workflow_for_run
from app.models.conversation import Conversation
from app.models.identity import User, Workspace, WorkspaceInvitation, WorkspaceMember
from app.models.knowledge import KnowledgeBase
from app.models.model_config import ModelConfig
from app.models.workflow import Workflow
from app.models.workspace_file import WorkspaceFile
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.knowledge_repository import KnowledgeRepository
from app.repositories.model_repository import ModelConfigRepository
from app.repositories.workflow_repository import WorkflowRepository
from app.repositories.workflow_run_repository import WorkflowRunRepository
from app.services import identity_service, workflow_preview_service, workflow_service
from app.services.workflow_checkpoint_service import WorkflowCheckpointService


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration PostgreSQL database",
)
class WorkspaceIdorIntegrationTests(unittest.TestCase):
    def test_workspace_a_cannot_read_workspace_b_resources(self) -> None:
        asyncio.run(self._assert_isolation())

    async def _assert_isolation(self) -> None:
        suffix = uuid.uuid4().hex
        workspace_a = str(uuid.uuid4())
        workspace_b = str(uuid.uuid4())
        kb_id = f"idor-kb-{suffix}"
        file_id = f"idor-file-{suffix}"
        model_id = str(uuid.uuid4())
        workflow_id = f"idor-workflow-{suffix}"
        conversation_id = f"idor-conversation-{suffix}"
        user_a_id = str(uuid.uuid4())
        user_b_id = str(uuid.uuid4())
        invitation_id = str(uuid.uuid4())
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with session_factory() as session:
                session.add_all([
                    Workspace(id=workspace_a, name=f"IDOR A {suffix}", slug=f"idor-a-{suffix}"),
                    Workspace(id=workspace_b, name=f"IDOR B {suffix}", slug=f"idor-b-{suffix}"),
                    User(id=user_a_id, email=f"idor-a-{suffix}@example.test", name="IDOR A", password_hash="test"),
                    User(id=user_b_id, email=f"idor-b-{suffix}@example.test", name="IDOR B", password_hash="test"),
                ])
                await session.commit()
                session.add_all([
                    WorkspaceMember(workspace_id=workspace_a, user_id=user_a_id, role="owner"),
                    WorkspaceMember(workspace_id=workspace_b, user_id=user_b_id, role="owner"),
                ])
                await session.commit()
                session.add_all([
                    KnowledgeBase(id=kb_id, workspace_id=workspace_b, name="B private knowledge"),
                    WorkspaceFile(
                        id=file_id,
                        workspace_id=workspace_b,
                        name="B-private.txt",
                        key=f"workspace/{workspace_b}/files/{file_id}_private.txt",
                        mime_type="text/plain",
                        size=1,
                    ),
                    ModelConfig(
                        id=model_id,
                        workspace_id=workspace_b,
                        provider_id="mock",
                        model_type="llm",
                        name="B private model",
                        model="mock-private",
                        api_key="",
                    ),
                    Workflow(id=workflow_id, name="B private workflow", tenant_id=workspace_b),
                    Conversation(
                        id=conversation_id,
                        workspace_id=workspace_b,
                        surface="workspace_agent",
                        scope_type="workspace",
                        scope_id=workspace_b,
                        key="idor",
                        title="B private conversation",
                    ),
                    WorkspaceInvitation(
                        id=invitation_id,
                        workspace_id=workspace_b,
                        email=f"invitee-{suffix}@example.test",
                        role="member",
                        token_hash=hashlib.sha256(f"token-{suffix}".encode()).hexdigest(),
                        invited_by=user_b_id,
                        expires_at=datetime.now(UTC) + timedelta(days=1),
                    ),
                ])
                await session.commit()

            async with session_factory() as session:
                knowledge_repo = KnowledgeRepository(session)
                model_repo = ModelConfigRepository(session)
                file_service = FileService(session)
                workflow_repo = WorkflowRepository(session)
                workflow_run_repo = WorkflowRunRepository(session)
                checkpoint_service = WorkflowCheckpointService(session)
                conversation_repo = ConversationRepository(session)
                user_a = await session.get(User, user_a_id)
                self.assertIsNone(await knowledge_repo.get_kb(kb_id, workspace_a))
                self.assertIsNone(await file_service.get_file(file_id, workspace_a))
                self.assertIsNone(await model_repo.get_enabled_by_id(model_id, workspace_a))
                self.assertIsNone(await knowledge_repo.update_kb(kb_id, workspace_a, name="A attempted update"))
                self.assertFalse(await knowledge_repo.delete_kb(kb_id, workspace_a))
                await model_repo.delete_by_ids([model_id], workspace_a)
                self.assertIsNone(await workflow_repo.get(workflow_id, tenant_id=workspace_a))
                self.assertFalse(await workflow_repo.delete(workflow_id, tenant_id=workspace_a))
                agent_registry = create_default_agent_tool_registry()
                agent_read = await agent_registry.execute(
                    "get_workflow",
                    {"workflow_id": workflow_id, "workspaceId": workspace_a},
                    session=session,
                )
                self.assertFalse(agent_read.ok)
                with self.assertRaises(HTTPException) as conversation_workflow_denied:
                    await _require_workspace_workflow(session, workflow_id, workspace_a)
                self.assertEqual(conversation_workflow_denied.exception.status_code, 404)
                self.assertIsNone(
                    await load_workflow_for_run(
                        workflow_id, session=session, workspace_id=workspace_a
                    )
                )
                subagent_validation = await _auto_validate_workflow(
                    workflow_id, session, workspace_id=workspace_a
                )
                self.assertIsNotNone(subagent_validation)
                self.assertFalse(subagent_validation["ok"] if subagent_validation else True)
                checkpoint = await checkpoint_service.create_checkpoint(
                    workflow_id=workflow_id,
                    label="B private checkpoint",
                    tenant_id=workspace_b,
                )
                self.assertIsNotNone(checkpoint)
                checkpoint_id = checkpoint["id"] if checkpoint else ""
                self.assertEqual(
                    await checkpoint_service.list_checkpoints(
                        workflow_id=workflow_id, tenant_id=workspace_a
                    ),
                    [],
                )
                self.assertIsNone(
                    await checkpoint_service.revert_to_checkpoint(
                        checkpoint_id, tenant_id=workspace_a
                    )
                )
                self.assertFalse(
                    await checkpoint_service.delete_checkpoint(
                        checkpoint_id, tenant_id=workspace_a
                    )
                )
                with self.assertRaisesRegex(ValueError, "current workspace"):
                    await workflow_repo.upsert_definition(
                        {"id": workflow_id, "name": "A attempted overwrite", "nodes": [], "edges": []},
                        tenant_id=workspace_a,
                    )
                with self.assertRaisesRegex(ValueError, "不存在"):
                    await workflow_service.run_workflow(
                        workflow_id,
                        "attempted cross-workspace run",
                        workspace_id=workspace_a,
                        session=session,
                    )
                self.assertEqual(
                    await workflow_run_repo.list_by_workflow(workflow_id, tenant_id=workspace_a),
                    [],
                )
                preview = await workflow_preview_service.create_workflow_preview(
                    workflow_id=workflow_id,
                    workspace_id=workspace_b,
                    conversation_id=None,
                    workflow={"id": workflow_id, "nodes": [], "edges": []},
                    workflow_diff={},
                    tool_calls=[],
                    base_workflow=None,
                )
                with self.assertRaisesRegex(workflow_preview_service.WorkflowPreviewError, "工作区"):
                    await workflow_preview_service.confirm_workflow_preview(
                        session,
                        workflow_id=workflow_id,
                        workspace_id=workspace_a,
                        preview_id=preview["id"],
                    )
                self.assertIsNone(await conversation_repo.get(conversation_id, workspace_a))
                self.assertFalse(await conversation_repo.delete(conversation_id, workspace_a))
                with self.assertRaises(HTTPException) as denied:
                    await identity_service.require_member(session, user_a_id, workspace_b)
                self.assertEqual(denied.exception.status_code, 403)
                with self.assertRaises(HTTPException) as invitation_list_denied:
                    await list_invitations(workspace_b, user_a, WorkspaceContext(workspace_a, user_a), session)
                self.assertEqual(invitation_list_denied.exception.status_code, 403)
                with self.assertRaises(HTTPException) as invitation_revoke_denied:
                    await revoke_invitation(
                        workspace_b, invitation_id, user_a, WorkspaceContext(workspace_a, user_a), session
                    )
                self.assertEqual(invitation_revoke_denied.exception.status_code, 403)
                b_workflow = await workflow_repo.get(workflow_id, tenant_id=workspace_b)
                self.assertIsNotNone(b_workflow)
                self.assertEqual(b_workflow.name if b_workflow else None, "B private workflow")
                self.assertIsNotNone(await conversation_repo.get(conversation_id, workspace_b))
                b_knowledge = await knowledge_repo.get_kb(kb_id, workspace_b)
                self.assertEqual(b_knowledge.name if b_knowledge else None, "B private knowledge")
                self.assertIsNotNone(await model_repo.get_enabled_by_id(model_id, workspace_b))
                invitation = await session.get(WorkspaceInvitation, invitation_id)
                self.assertIsNotNone(invitation)
                self.assertIsNone(invitation.revoked_at if invitation else None)
        finally:
            async with session_factory() as session:
                await session.execute(delete(ModelConfig).where(ModelConfig.id == model_id))
                await session.execute(delete(WorkspaceFile).where(WorkspaceFile.id == file_id))
                await session.execute(delete(KnowledgeBase).where(KnowledgeBase.id == kb_id))
                await session.execute(delete(Conversation).where(Conversation.id == conversation_id))
                await session.execute(delete(Workflow).where(Workflow.id == workflow_id))
                await session.execute(delete(WorkspaceInvitation).where(WorkspaceInvitation.id == invitation_id))
                await session.execute(
                    delete(WorkspaceMember).where(WorkspaceMember.workspace_id.in_([workspace_a, workspace_b]))
                )
                await session.execute(delete(Workspace).where(Workspace.id.in_([workspace_a, workspace_b])))
                await session.execute(delete(User).where(User.id.in_([user_a_id, user_b_id])))
                await session.commit()
            await engine.dispose()
