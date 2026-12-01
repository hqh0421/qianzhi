"""v2.9.2 资源归属 A/B 双用户矩阵——真实 PostgreSQL（opt-in）。

前置：QIANZHI_RUN_INTEGRATION_TESTS=1 + 本地集成 PG（与
test_idor_workspace_integration.py 同一口径）。覆盖 05/FR-2、04/FR-1、
04/FR-2 的服务层可见集合 enforcement；HTTP 路由层为同参数薄透传，
端到端冒烟随本地验证栈执行（见 v2.9.2 映射表行说明）。

口径（2026-11-26 用户拍板）：team 全员可见；personal 仅创建者与
Owner/Admin（管理员读取留 resource.admin_access 审计——路由层）；
普通成员之间互不可见。
"""

import asyncio
import os
import unittest
import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.core.file_system.service import FileService
from app.core.file_system.visibility import admin_viewed
from app.models.identity import User, Workspace, WorkspaceMember
from app.models.knowledge import KnowledgeBase
from app.models.workspace_file import WorkspaceFile
from app.repositories.knowledge_repository import KnowledgeRepository
from app.services.knowledge_service import KnowledgeService


def _make_file(file_id: str, workspace_id: str, name: str, *, creator: str, scope: str) -> WorkspaceFile:
    return WorkspaceFile(
        id=file_id,
        workspace_id=workspace_id,
        name=name,
        key=f"workspace/{workspace_id}/files/{file_id}_{name}",
        mime_type="text/plain",
        size=1,
        created_by=creator,
        resource_scope=scope,
    )


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration PostgreSQL database",
)
class ResourceScopePgMatrixTests(unittest.TestCase):
    def test_personal_files_and_kbs_are_invisible_to_other_members(self) -> None:
        asyncio.run(self._run_matrix())

    async def _run_matrix(self) -> None:
        suffix = uuid.uuid4().hex
        workspace_id = str(uuid.uuid4())
        owner_id = str(uuid.uuid4())
        admin_id = str(uuid.uuid4())
        member_a = str(uuid.uuid4())  # 资源创建者
        member_b = str(uuid.uuid4())  # 普通成员（不可见 A 的 personal）
        a_personal_file = f"pg-scope-file-a-{suffix}"
        team_file = f"pg-scope-file-team-{suffix}"
        a_personal_kb = f"pg-scope-kb-a-{suffix}"
        team_kb = f"pg-scope-kb-team-{suffix}"
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        # retrieve 门禁走 KnowledgeService 内的全局 session_factory——测试进程无 lifespan，显式初始化
        from app.db import session_factory as global_session_factory

        global_session_factory.ensure_configured()
        try:
            async with session_factory() as session:
                session.add_all([
                    Workspace(id=workspace_id, name=f"Scope W {suffix}", slug=f"scope-{suffix}"),
                    User(id=owner_id, email=f"scope-o-{suffix}@example.test", name="Owner", password_hash="test"),
                    User(id=admin_id, email=f"scope-ad-{suffix}@example.test", name="Admin", password_hash="test"),
                    User(id=member_a, email=f"scope-a-{suffix}@example.test", name="MemberA", password_hash="test"),
                    User(id=member_b, email=f"scope-b-{suffix}@example.test", name="MemberB", password_hash="test"),
                ])
                await session.commit()
                session.add_all([
                    WorkspaceMember(workspace_id=workspace_id, user_id=owner_id, role="owner"),
                    WorkspaceMember(workspace_id=workspace_id, user_id=admin_id, role="admin"),
                    WorkspaceMember(workspace_id=workspace_id, user_id=member_a, role="member"),
                    WorkspaceMember(workspace_id=workspace_id, user_id=member_b, role="member"),
                    _make_file(a_personal_file, workspace_id, "a-personal.txt", creator=member_a, scope="personal"),
                    _make_file(team_file, workspace_id, "team.txt", creator=member_a, scope="team"),
                    KnowledgeBase(
                        id=a_personal_kb,
                        workspace_id=workspace_id,
                        name="A personal knowledge",
                        created_by=member_a,
                        resource_scope="personal",
                    ),
                    KnowledgeBase(
                        id=team_kb,
                        workspace_id=workspace_id,
                        name="Team knowledge",
                        created_by=member_a,
                        resource_scope="team",
                    ),
                ])
                await session.commit()

            async with session_factory() as session:
                file_svc = FileService(session)
                kb_repo = KnowledgeRepository(session)
                kb_service = KnowledgeService()

                # ── 文件域单资源（05/FR-2）：B → A 的 personal = None；team 全员可见 ──
                self.assertIsNone(await file_svc.get_file(a_personal_file, workspace_id, actor_user_id=member_b))
                self.assertIsNotNone(
                    await file_svc.get_file(team_file, workspace_id, actor_user_id=member_b)
                )
                # 05/FR-4：越权探测留 access.denied 审计（无文件名/内容），读侧仍与不存在一致
                from sqlalchemy import select as sa_select

                from app.models.identity import AuditLog

                denied = (
                    await session.execute(
                        sa_select(AuditLog).where(
                            AuditLog.action == "access.denied",
                            AuditLog.resource_type == "file",
                            AuditLog.resource_id == a_personal_file,
                            AuditLog.actor_id == member_b,
                        )
                    )
                ).scalars().all()
                self.assertGreaterEqual(len(denied), 1)
                self.assertNotIn("a-personal.txt", str(denied[0].metadata))
                # A 本人可见
                a_view = await file_svc.get_file(a_personal_file, workspace_id, actor_user_id=member_a)
                self.assertIsNotNone(a_view)
                # Owner/Admin 可见，且 admin_viewed 标记为真（路由层据此落审计）
                for viewer in (owner_id, admin_id):
                    record = await file_svc.get_file(
                        a_personal_file, workspace_id, actor_user_id=viewer, actor_is_owner_admin=True
                    )
                    self.assertIsNotNone(record)
                    self.assertTrue(admin_viewed(record, user_id=viewer))

                # ── 文件域列表（05/FR-2）：B 只见 team；Admin 见全部 ──
                b_list = await file_svc.list_files(workspace_id, actor_user_id=member_b)
                b_ids = {f.id for f in b_list.files}
                self.assertEqual(b_ids, {team_file})
                admin_list = await file_svc.list_files(
                    workspace_id, actor_user_id=admin_id, actor_is_owner_admin=True
                )
                self.assertLessEqual({a_personal_file, team_file}, {f.id for f in admin_list.files})

                # ── 知识库域（04/FR-1）：同口径 ──
                self.assertIsNone(
                    await kb_repo.get_kb(a_personal_kb, workspace_id, actor_user_id=member_b)
                )
                self.assertIsNotNone(
                    await kb_repo.get_kb(a_personal_kb, workspace_id, actor_user_id=member_a)
                )
                self.assertIsNotNone(
                    await kb_repo.get_kb(
                        a_personal_kb, workspace_id, actor_user_id=admin_id, actor_is_owner_admin=True
                    )
                )
                b_kb_list, b_kb_total = await kb_repo.list_kbs(workspace_id, actor_user_id=member_b)
                self.assertEqual({item["kb"].id for item in b_kb_list}, {team_kb})
                self.assertEqual(b_kb_total, 1)

                # ── 检索门禁（04/FR-2）：B 检索 A 的 personal KB → 统一 not found ──
                from app.schemas.knowledge import RetrieveRequest

                with self.assertRaisesRegex(ValueError, "not found"):
                    await kb_service.retrieve(
                        a_personal_kb,
                        workspace_id,
                        RetrieveRequest(query="任意查询"),
                        actor_user_id=member_b,
                    )
                # Owner/Admin 过门禁（后续在嵌入模型解析处报错——错误信息不含 not found）
                with self.assertRaises(Exception) as admin_retrieve:
                    await kb_service.retrieve(
                        a_personal_kb,
                        workspace_id,
                        RetrieveRequest(query="任意查询"),
                        actor_user_id=admin_id,
                        actor_is_owner_admin=True,
                    )
                self.assertNotIn("not found", str(admin_retrieve.exception))
        finally:
            async with session_factory() as session:
                await session.execute(delete(WorkspaceFile).where(WorkspaceFile.id.in_([a_personal_file, team_file])))
                await session.execute(delete(KnowledgeBase).where(KnowledgeBase.id.in_([a_personal_kb, team_kb])))
                await session.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id))
                await session.execute(delete(Workspace).where(Workspace.id == workspace_id))
                await session.execute(delete(User).where(User.id.in_([owner_id, admin_id, member_a, member_b])))
                await session.commit()
            await engine.dispose()


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
