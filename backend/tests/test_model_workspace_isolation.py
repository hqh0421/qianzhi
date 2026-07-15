"""Regression tests for workspace-scoped model configuration access."""

from __future__ import annotations

import inspect

import pytest

from app.models.conversation import Conversation
from app.models.dynamic_tool import DynamicTool
from app.models.model_config import ModelConfig
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.dynamic_tool_repository import DynamicToolRepository
from app.repositories.model_repository import ModelConfigRepository
from app.services.model_service import ModelConfigService


class _ScalarResult:
    def all(self) -> list:
        return []

    def first(self):
        return None

    def scalar_one_or_none(self):
        return None


class _ExecuteResult:
    def scalars(self) -> _ScalarResult:
        return _ScalarResult()

    def scalar_one_or_none(self):
        return None


class _RecordingSession:
    def __init__(self) -> None:
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        return _ExecuteResult()


def _assert_workspace_predicate(statement, workspace_id: str) -> None:
    compiled = statement.compile()
    assert "model_configs.workspace_id" in str(statement)
    assert workspace_id in compiled.params.values()


def test_model_config_workspace_id_is_required_foreign_key() -> None:
    column = ModelConfig.__table__.c.workspace_id

    assert column.nullable is False
    assert {foreign_key.target_fullname for foreign_key in column.foreign_keys} == {"workspaces.id"}


def test_dynamic_tool_uses_workspace_foreign_key_and_composite_name() -> None:
    column = DynamicTool.__table__.c.workspace_id
    unique_columns = {
        tuple(item.name for item in constraint.columns)
        for constraint in DynamicTool.__table__.constraints
        if constraint.name == "uq_dynamic_tools_workspace_name"
    }

    assert column.nullable is False
    assert {foreign_key.target_fullname for foreign_key in column.foreign_keys} == {"workspaces.id"}
    assert unique_columns == {("workspace_id", "name")}


def test_conversation_uses_workspace_foreign_key_and_composite_scope() -> None:
    column = Conversation.__table__.c.workspace_id
    unique_columns = {
        tuple(item.name for item in constraint.columns)
        for constraint in Conversation.__table__.constraints
        if constraint.name == "uq_conversations_workspace_scope_key"
    }

    assert column.nullable is False
    assert {foreign_key.target_fullname for foreign_key in column.foreign_keys} == {"workspaces.id"}
    assert unique_columns == {("workspace_id", "surface", "scope_type", "scope_id", "key")}


@pytest.mark.asyncio
async def test_repository_reads_are_always_workspace_scoped() -> None:
    session = _RecordingSession()
    repository = ModelConfigRepository(session)  # type: ignore[arg-type]

    await repository.list_all("workspace-a")
    await repository.get_default_by_type("llm", "workspace-b")
    await repository.get_enabled_by_id("config-id", "workspace-c")
    await repository.find_by_provider_model("openai", "gpt-test", "workspace-d")

    for statement, workspace_id in zip(
        session.statements,
        ("workspace-a", "workspace-b", "workspace-c", "workspace-d"),
        strict=True,
    ):
        _assert_workspace_predicate(statement, workspace_id)


@pytest.mark.asyncio
async def test_repository_mutations_are_always_workspace_scoped() -> None:
    session = _RecordingSession()
    repository = ModelConfigRepository(session)  # type: ignore[arg-type]

    await repository.delete_by_ids(["config-id"], "workspace-a")
    await repository.delete_all("workspace-b")
    await repository.clear_default_flags("llm", "workspace-c")

    for statement, workspace_id in zip(
        session.statements,
        ("workspace-a", "workspace-b", "workspace-c"),
        strict=True,
    ):
        _assert_workspace_predicate(statement, workspace_id)


@pytest.mark.asyncio
async def test_dynamic_tool_reads_are_workspace_scoped() -> None:
    session = _RecordingSession()
    repository = DynamicToolRepository(session)  # type: ignore[arg-type]

    await repository.list("workspace-a")
    await repository.get_by_name("tool-name", "workspace-b")

    assert "dynamic_tools.workspace_id" in str(session.statements[0])
    assert "workspace-a" in session.statements[0].compile().params.values()
    assert "dynamic_tools.workspace_id" in str(session.statements[1])
    assert "workspace-b" in session.statements[1].compile().params.values()


@pytest.mark.asyncio
async def test_conversation_default_lookup_is_workspace_scoped() -> None:
    session = _RecordingSession()
    repository = ConversationRepository(session)  # type: ignore[arg-type]
    repository._ensure_schema = _noop  # type: ignore[method-assign]

    await repository.get_by_scope_and_key(
        "workflow_copilot",
        "workflow",
        "workflow-id",
        "workspace-a",
    )

    statement = session.statements[0]
    assert "conversations.workspace_id" in str(statement)
    assert "workspace-a" in statement.compile().params.values()


async def _noop() -> None:
    return None


@pytest.mark.parametrize(
    ("method", "parameter"),
    [
        (ModelConfigService.get_config, "workspace_id"),
        (ModelConfigService.get_default_config, "workspace_id"),
        (ModelConfigService.get_config_by_id, "workspace_id"),
        (ModelConfigService.resolve_config, "workspace_id"),
        (ModelConfigService.get_catalog, "workspace_id"),
        (ModelConfigService.save_config, "workspace_id"),
        (ModelConfigService.save_catalog, "workspace_id"),
    ],
)
def test_service_workspace_id_cannot_be_omitted(method, parameter: str) -> None:
    signature = inspect.signature(method)

    assert signature.parameters[parameter].default is inspect.Parameter.empty
