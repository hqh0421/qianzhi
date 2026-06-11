from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置，从环境变量或 .env 文件读取。"""

    # 应用
    app_name: str = "千智 API"
    app_env: str = "development"
    secret_key: str = "change-me-in-production"
    debug: bool = True

    # 数据库
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/qianzhi"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # 默认模型
    default_model_provider: str = "mock"
    default_model_name: str = "mock-deepseek-chat"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
