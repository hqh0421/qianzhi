import asyncio
import unittest

from fastapi import HTTPException

from app.api.v1.identity import WorkspaceContext, ensure_workspace_context, require_workspace_capability
from app.services.identity_service import capabilities_for_role, has_capability


class WorkspaceCapabilityTests(unittest.TestCase):
    def test_capabilities_are_server_owned_and_role_specific(self) -> None:
        self.assertTrue(has_capability("owner", "credential.manage"))
        self.assertTrue(has_capability("owner", "workspace.member.remove"))
        self.assertTrue(has_capability("admin", "integration.manage"))
        self.assertTrue(has_capability("editor", "workflow.edit"))
        self.assertTrue(has_capability("editor", "model.read"))
        self.assertTrue(has_capability("member", "workflow.run"))
        self.assertTrue(has_capability("member", "file.write"))
        self.assertFalse(has_capability("member", "workflow.edit"))
        self.assertFalse(has_capability("admin", "workspace.member.remove"))
        self.assertFalse(has_capability("member", "file.delete"))
        self.assertFalse(has_capability("viewer", "file.write"))
        self.assertFalse(has_capability("viewer", "model.read"))
        self.assertTrue(capabilities_for_role("viewer")["knowledge.read"])
        self.assertFalse(capabilities_for_role("viewer")["knowledge.edit"])

    def test_capability_dependency_accepts_authorized_member(self) -> None:
        dependency = require_workspace_capability("workflow.run")
        context = WorkspaceContext("workspace-a", None, "member")

        self.assertEqual(asyncio.run(dependency(context)).workspace_id, "workspace-a")

    def test_capability_dependency_rejects_unauthorized_member(self) -> None:
        dependency = require_workspace_capability("credential.manage")
        context = WorkspaceContext("workspace-a", None, "editor")

        with self.assertRaises(HTTPException) as exc_info:
            asyncio.run(dependency(context))

        self.assertEqual(exc_info.exception.status_code, 403)

    def test_unknown_capability_cannot_be_registered(self) -> None:
        with self.assertRaisesRegex(ValueError, "未知工作区能力"):
            require_workspace_capability("workspace.arbitrary")

    def test_path_scoped_identity_route_must_match_workspace_context(self) -> None:
        context = WorkspaceContext("workspace-a", None, "admin")
        ensure_workspace_context(context, "workspace-a")
        with self.assertRaises(HTTPException) as exc_info:
            ensure_workspace_context(context, "workspace-b")
        self.assertEqual(exc_info.exception.status_code, 403)
