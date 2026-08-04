"""Application-side Alembic helpers for local development."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.libs.logging import get_logger

logger = get_logger("db.migrations")

_DEVELOPMENT_ENVIRONMENTS = {"dev", "development", "local"}
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def upgrade_database_for_development(app_env: str) -> bool:
    """Optionally upgrade the local database during API process startup.

    ``scripts/dev.ps1`` is the default migration owner. Running Alembic again in
    every ``uvicorn --reload`` child can start concurrent upgrades and block API
    startup, so the in-process fallback is deliberately opt-in.
    """
    if app_env.strip().lower() not in _DEVELOPMENT_ENVIRONMENTS:
        return False
    if os.getenv("QIANZHI_AUTO_MIGRATE_ON_START", "").strip().lower() not in {
        "1",
        "true",
        "yes",
        "on",
    }:
        logger.info(
            "Development database auto-migration skipped; "
            "run Alembic before startup or set QIANZHI_AUTO_MIGRATE_ON_START=true"
        )
        return False

    alembic_config = Config(str(_BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))

    logger.info("Development database auto-migration starting")
    command.upgrade(alembic_config, "head")
    logger.info("Development database auto-migration completed")
    return True
