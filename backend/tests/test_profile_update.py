import unittest
from pathlib import Path

from pydantic import ValidationError

from app.schemas.identity import UpdateProfileRequest


class ProfileUpdateTests(unittest.TestCase):
    def test_profile_accepts_supported_small_image_data_url(self) -> None:
        profile = UpdateProfileRequest(name="测试用户", avatar="data:image/png;base64,aGVsbG8=")
        self.assertEqual(profile.name, "测试用户")

    def test_profile_rejects_unsupported_avatar_format(self) -> None:
        with self.assertRaises(ValidationError):
            UpdateProfileRequest(name="测试用户", avatar="data:image/gif;base64,aGVsbG8=")

    def test_profile_update_route_records_only_changed_field_names(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "identity.py").read_text(encoding="utf-8")
        self.assertIn('action="auth.profile_updated"', source)
        self.assertIn('metadata={"fields": changed_fields}', source)
        self.assertNotIn('metadata={"avatar":', source)
