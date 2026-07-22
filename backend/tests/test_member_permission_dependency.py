"""Guard against member lifecycle routes drifting back to fixed role checks."""

from pathlib import Path
import unittest


class MemberPermissionDependencyTests(unittest.TestCase):
    def test_member_and_invitation_mutations_use_capabilities(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "identity.py").read_text(encoding="utf-8")
        for capability in (
            'require_workspace_capability("workspace.member.manage")',
            'require_workspace_capability("workspace.member.remove")',
            'require_workspace_capability("workspace.owner.transfer")',
        ):
            self.assertIn(capability, source)

    def test_migrated_routes_bind_path_to_workspace_context(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "identity.py").read_text(encoding="utf-8")
        for endpoint in (
            "add_member",
            "update_member",
            "remove_member",
            "transfer_workspace_owner",
            "list_invitations",
            "create_invitation",
            "resend_invitation",
            "revoke_invitation",
        ):
            start = source.index(f"async def {endpoint}")
            end = source.find("\n\n@router", start + 1)
            block = source[start : end if end != -1 else None]
            self.assertIn("ensure_workspace_context(context, workspace_id)", block)
