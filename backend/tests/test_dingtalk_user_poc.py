import pytest

import app.services.dingtalk_user_poc_service as poc_module
from app.config import settings
from app.services.dingtalk_user_poc_service import DingTalkUserPocService


@pytest.mark.asyncio
async def test_dingtalk_poc_offline_baseline_preserves_enterprise_connector(monkeypatch):
    monkeypatch.setattr(settings, "dingtalk_dws_poc_enabled", False)
    result = await DingTalkUserPocService().discover()
    assert result["mode"] == "offline_baseline"
    assert result["authFlows"] == ["browser_loopback", "device_flow"]
    assert "calendar" in result["products"] and "todo" in result["products"]
    assert result["enterpriseAppConnectorPreserved"] is True


@pytest.mark.asyncio
async def test_dingtalk_poc_live_mode_discovers_schema_without_business_calls(monkeypatch):
    service = DingTalkUserPocService()
    monkeypatch.setattr(settings, "dingtalk_dws_poc_enabled", True)
    monkeypatch.setattr(poc_module.shutil, "which", lambda _name: "dws")
    calls = []

    async def schema(executable):
        calls.append(executable)
        return {"tools": [{"product": "calendar"}, {"productId": "todo"}]}

    service._run_schema = schema
    result = await service.discover()
    assert calls == ["dws"]
    assert result["mode"] == "live_schema"
    assert result["products"] == ["calendar", "todo"]
    assert len(result["schemaSha256"]) == 64
    assert result["enterpriseAppConnectorPreserved"] is True
