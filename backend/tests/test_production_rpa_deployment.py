from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


def _environment(service: dict) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in service.get("environment", []):
        key, _, value = item.partition("=")
        result[key] = value
    return result


def test_production_compose_keeps_rpa_internal_traffic_off_proxy() -> None:
    compose = yaml.safe_load((ROOT / "docker" / "docker-compose.bundle.yaml").read_text(encoding="utf-8"))
    services = compose["services"]

    assert {"backend", "worker", "rpa-worker", "steel-browser"} <= services.keys()
    for service_name in ("backend", "worker"):
        env = _environment(services[service_name])
        assert env["RPA_WORKER_ENDPOINT"] == "http://rpa-worker:18310"
        assert env["STEEL_BROWSER_URL"] == "http://steel-browser:3000"
        assert env["STEEL_WORKER_CDP_URL"] == "http://steel-browser:9223"
        assert {"steel-browser", "rpa-worker"} <= set(env["NO_PROXY"].split(","))
        assert env["no_proxy"] == env["NO_PROXY"]

    worker_env = _environment(services["rpa-worker"])
    assert worker_env["RPA_WORKER_ALLOWED_CDP_HOSTS"] == "steel-browser"
    assert "ports" not in services["rpa-worker"]
    assert "ports" not in services["steel-browser"]


def test_production_build_includes_rpa_worker_image() -> None:
    script = (ROOT / "scripts" / "build.ps1").read_text(encoding="utf-8")
    assert '"rpa-worker"' in script
    assert '"qianzhi-rpa-worker"' in script
    # 自 v2.4 起镜像 tag 一律来自版本解析，脚本里不得再出现 :v1 / :latest 这类
    # 浮动别名——按浮动 tag 构建会让产物无法追溯回发布版本。
    assert "$imageTag" in script
