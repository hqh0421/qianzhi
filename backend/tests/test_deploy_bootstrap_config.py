"""部署初始化链路的静态回归防线。

2026-11-11 本地镜像联调暴露三个既存缺陷：生产镜像漏打 Alembic 脚本、
空库同时跑 legacy_init.sql 与全量迁移链、OCR 上游镜像层损坏。
这里用纯文本断言锁住修复后的仓库规则，不依赖 Docker / 数据库。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _without_comments(text: str) -> str:
    """配置断言只看生效行，注释里提到历史镜像/SQL 名不算残留引用。"""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


def test_production_image_carries_alembic_scripts() -> None:
    """deploy 脚本在 backend 容器内跑迁移，镜像必须自带 alembic.ini 与 migrations/。"""
    dockerignore = _read("backend/.dockerignore").splitlines()
    assert not any(line.strip() == "migrations/" for line in dockerignore)

    dockerfile = _read("backend/Dockerfile")
    assert "test -f /app/alembic.ini" in dockerfile
    assert "test -f /app/migrations/env.py" in dockerfile


def test_bundle_compose_uses_alembic_as_only_schema_source() -> None:
    """legacy_init.sql 不得再进 initdb.d；首次部署由一次性 migrations 服务建表。"""
    compose = _read("docker/docker-compose.bundle.yaml")
    active = _without_comments(compose)
    assert "legacy_init.sql" not in active
    assert "migrations:" in active
    # Phase 5 后迁移服务两步串行：Alembic（public schema）+ 运行时 schema provision
    # （agent_graph_snapshots 等自有表，API 启动只校验不自建）。
    assert (
        'command: ["sh", "-c", "python -m alembic upgrade head && '
        'python -m app.core.agent.runtime_provision"]' in active
    )
    assert active.count("condition: service_completed_successfully") == 2

    # app.config.Settings 在 APP_ENV=production 下校验这些必填项，
    # 一次性迁移容器同样要带上，否则 import 阶段直接失败。
    bootstrap = compose.split("  backend:")[0]
    for key in (
        "API_ENCRYPTION_KEY",
        "INTEGRATION_OAUTH_CALLBACK_BASE_URL",
        "SKILL_RUNNER_INTERNAL_TOKEN",
        "RPA_WORKER_INTERNAL_TOKEN",
    ):
        assert key in bootstrap


def test_deploy_script_migrates_before_restarting_services() -> None:
    script = _read("scripts/deploy-v2-remote.sh")
    assert "compose run --rm --no-deps migrations" in script
    assert script.index("compose run --rm --no-deps migrations") < script.index(
        "--force-recreate web backend worker"
    )
    assert "docker exec qianzhi-backend uv run python -m alembic" not in script


def test_ocr_service_is_self_hosted_and_versioned() -> None:
    """损坏的上游镜像不能留在构建或部署链路里。"""
    bundle = _without_comments(_read("docker/docker-compose.bundle.yaml"))
    dev = _without_comments(_read("docker/docker-compose.yaml"))
    build = _read("scripts/build.ps1")

    assert "blazordevlab/paddleocrapi" not in bundle
    assert "blazordevlab/paddleocrapi" not in dev
    assert "qianzhi-paddleocr:${APP_IMAGE_TAG" in bundle
    assert 'Original = "blazordevlab/paddleocrapi:latest"' not in build
    assert '"ocr"' in build
    assert (ROOT / "backend/runtimes/ocr_service/main.py").is_file()

    service = _read("backend/runtimes/ocr_service/main.py")
    for endpoint in ("/ocr/predict-by-file", "/ocr/predict-by-base64", "/health"):
        assert endpoint in service
    assert '"resultcode": 200' in service
