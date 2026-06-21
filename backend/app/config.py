from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_name: str = "Qianzhi API"
    app_env: str = "development"
    secret_key: str = "change-me-in-production"
    debug: bool = True

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:15432/qianzhi"

    redis_url: str = "redis://localhost:16379/0"
    celery_broker_url: str = "redis://localhost:16379/1"
    celery_result_backend: str = "redis://localhost:16379/2"

    # MinIO 对象存储配置
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "qianzhi"
    minio_secure: bool = False

    default_model_provider: str = "mock"
    default_model_name: str = "mock-deepseek-chat"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
