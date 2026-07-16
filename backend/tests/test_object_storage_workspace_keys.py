from __future__ import annotations

import pytest

from app.services.object_storage_service import (
    build_knowledge_upload_object_name,
    build_workspace_object_name,
    build_workspace_object_prefix,
    object_belongs_to_workspace,
)


def test_workspace_object_key_layout_is_domain_scoped():
    assert build_workspace_object_prefix("workspace-a") == "workspace/workspace-a/"
    assert build_workspace_object_prefix("workspace-a", "temp") == "workspace/workspace-a/temp/"
    assert build_workspace_object_name(
        "workspace-a", "files", "file-1", "../方案.pdf"
    ) == "workspace/workspace-a/files/file-1_方案.pdf"
    assert build_knowledge_upload_object_name(
        "workspace-a", "kb-1", "upload-1", "制度.pdf"
    ) == "workspace/workspace-a/knowledge/kb-1/upload-1_制度.pdf"


def test_workspace_object_key_rejects_unsafe_segments():
    with pytest.raises(ValueError):
        build_workspace_object_prefix("../workspace-a")
    with pytest.raises(ValueError):
        build_workspace_object_name("workspace-a", "../files", "file-1", "a.txt")


def test_workspace_object_boundary_uses_full_prefix():
    assert object_belongs_to_workspace("workspace/workspace-a/files/a.txt", "workspace-a")
    assert not object_belongs_to_workspace("workspace/workspace-ab/files/a.txt", "workspace-a")
    assert not object_belongs_to_workspace("knowledge_uploads/kb/a.txt", "workspace-a")
