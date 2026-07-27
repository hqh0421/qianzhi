from __future__ import annotations

import io
import unittest
import zipfile

from app.models.workspace_skill import WorkspaceSkill
from app.services.workspace_skill_import_service import create_manual_skill_package, parse_skill_package
from app.services.workspace_skill_storage_service import WorkspaceSkillStorageService


class _FakeObjectStorage:
    bucket = "test-bucket"

    def __init__(self) -> None:
        self.uploads: dict[str, bytes] = {}

    async def upload_workspace_bytes(self, **kwargs):
        key = (
            f"workspace/{kwargs['workspace_id']}/{kwargs['category']}/"
            f"{kwargs['subfolder']}/{kwargs['object_id']}_{kwargs['file_name']}"
        )
        self.uploads[key] = kwargs["data"]
        return key

    async def download_bytes(self, object_name: str):
        return self.uploads[object_name], object_name


class WorkspaceSkillPackageStorageTests(unittest.IsolatedAsyncioTestCase):
    def test_manual_skill_is_normalized_to_named_zip(self):
        package = create_manual_skill_package("简明回答", "简洁回答问题", "第一行输出结论。")
        same_package = create_manual_skill_package("简明回答", "简洁回答问题", "第一行输出结论。")

        self.assertEqual(package.package_filename, "简明回答.zip")
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(package.package_bytes)))
        self.assertEqual(package.content_hash, same_package.content_hash)
        with zipfile.ZipFile(io.BytesIO(package.package_bytes)) as archive:
            self.assertEqual(archive.namelist(), ["SKILL.md"])
            skill_md = archive.read("SKILL.md").decode("utf-8")
        self.assertIn("name: 简明回答", skill_md)
        self.assertIn("第一行输出结论。", skill_md)

    def test_zip_package_preserves_binary_files_and_exposes_text_resources(self):
        source = io.BytesIO()
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("demo/SKILL.md", "---\nname: demo\ndescription: test\n---\nRun it.")
            archive.writestr("demo/scripts/run.py", "print('ok')")
            archive.writestr("demo/assets/logo.png", b"\x89PNG\r\n\x1a\n")

        package = parse_skill_package(source.getvalue(), filename="source.zip", source_path="demo")

        with zipfile.ZipFile(io.BytesIO(package.package_bytes)) as archive:
            self.assertEqual(
                set(archive.namelist()),
                {"SKILL.md", "scripts/run.py", "assets/logo.png"},
            )
            self.assertEqual(archive.read("assets/logo.png"), b"\x89PNG\r\n\x1a\n")
        self.assertEqual(package.files["scripts/run.py"], "print('ok')")
        self.assertIn("assets/logo.png", package.manifest["binaryResources"])

    async def test_storage_key_and_download_are_workspace_and_skill_scoped(self):
        fake = _FakeObjectStorage()
        storage = WorkspaceSkillStorageService(fake)
        package = create_manual_skill_package("demo", "test", "hello")
        key = await storage.upload_package(
            workspace_id="ws-a",
            skill_id="skill-a",
            skill_name="demo",
            content_hash=package.content_hash,
            package_bytes=package.package_bytes,
            package_filename=package.package_filename,
        )
        skill = WorkspaceSkill(
            id="skill-a",
            workspace_id="ws-a",
            name="demo",
            package_object_key=key,
            package_filename=package.package_filename,
        )

        self.assertTrue(key.startswith("workspace/ws-a/skills/skill-a/"))
        self.assertTrue(key.endswith("_demo.zip"))
        self.assertEqual(await storage.download_package(skill), package.package_bytes)

        skill.content_hash = "0" * 64
        with self.assertRaisesRegex(ValueError, "哈希校验失败"):
            await storage.download_package(skill)

        skill.content_hash = package.content_hash
        skill.workspace_id = "ws-b"
        with self.assertRaisesRegex(ValueError, "不属于当前工作区"):
            await storage.download_package(skill)


if __name__ == "__main__":
    unittest.main()
