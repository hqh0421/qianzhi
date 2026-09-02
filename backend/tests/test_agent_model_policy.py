from types import SimpleNamespace

import pytest

from app.core.agent.model_policy import resolve_role_model


@pytest.mark.asyncio
async def test_role_model_without_session_inherits_default():
    default = SimpleNamespace(model="default")
    resolved = await resolve_role_model(None, "workspace", "executor", default)
    assert resolved.config is default
    assert resolved.inherited is True
