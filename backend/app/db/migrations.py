"""Application-side Alembic helpers for local development."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.libs.logging import get_logger

logger = get_logger("db.migrations")

_DEVELOPMENT_ENVIRONMENTS = {"dev", "development", "local"}
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def upgrade_database_for_development(app_env: str) -> bool:
    """Upgrade the local database on every development API process start.

    Uvicorn reloads the application process without re-running ``scripts/dev.ps1``.
    Keeping this development-only hook closes that gap when a pull introduces new
    migrations while the API is already running.
    """
    if app_env.strip().lower() not in _DEVELOPMENT_ENVIRONMENTS:
        return False

    alembic_config = Config(str(_BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))

    logger.info("Development database auto-migration starting")
    command.upgrade(alembic_config, "head")
    logger.info("Development database auto-migration completed")
    return True
