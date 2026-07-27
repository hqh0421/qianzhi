"""Skill Runner 独立环境配置。"""

from pydantic_settings import BaseSettings


class RunnerSettings(BaseSettings):
    internal_token: str = "change-me-skill-runner"
    temp_root: str = "/tmp"
    max_package_bytes: int = 20 * 1024 * 1024
    max_input_bytes: int = 1024 * 1024
    max_archive_entries: int = 1000
    max_uncompressed_bytes: int = 80 * 1024 * 1024
    max_timeout_seconds: int = 120
    max_memory_bytes: int = 512 * 1024 * 1024
    max_processes: int = 32
    max_output_files: int = 50
    max_artifact_bytes: int = 20 * 1024 * 1024
    max_total_artifact_bytes: int = 50 * 1024 * 1024
    max_log_bytes: int = 64 * 1024

    model_config = {"env_prefix": "SKILL_RUNNER_"}


settings = RunnerSettings()
