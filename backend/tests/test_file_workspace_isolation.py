import inspect
import sys
import types

minio_module = types.ModuleType("minio")
minio_module.Minio = object
minio_error_module = types.ModuleType("minio.error")
minio_error_module.S3Error = Exception
sys.modules.setdefault("minio", minio_module)
sys.modules.setdefault("minio.error", minio_error_module)

from app.core.agent.tools.file.file_append import _FileAppendInput
from app.core.agent.tools.file.file_delete import _InputModel as FileDeleteInput
from app.core.agent.tools.file.file_get_content import _FileGetContentInput
from app.core.agent.tools.file.file_manage_sharing import _FileManageSharingInput
from app.core.agent.tools.file.file_move import _InputModel as FileMoveInput
from app.core.agent.tools.file.file_patch import _InputModel as FilePatchInput
from app.core.agent.tools.file.file_read import _FileReadInput
from app.core.agent.tools.file.file_rename import _InputModel as FileRenameInput
from app.core.file_system.service import FileService


def test_file_service_mutations_accept_workspace_scope() -> None:
    for method_name in (
        "update_file_content",
        "rename_file",
        "move_file",
        "delete_file",
        "permanent_delete_file",
        "get_file_content",
        "download_as_temp",
    ):
      signature = inspect.signature(getattr(FileService, method_name))
      assert "workspace_id" in signature.parameters


def test_agent_file_tools_keep_workspace_id_in_schema() -> None:
    for model in (
        _FileAppendInput,
        FileDeleteInput,
        _FileGetContentInput,
        _FileManageSharingInput,
        FileMoveInput,
        FilePatchInput,
        _FileReadInput,
        FileRenameInput,
    ):
        assert "workspace_id" in model.model_fields
        assert model.model_fields["workspace_id"].alias == "workspaceId"
