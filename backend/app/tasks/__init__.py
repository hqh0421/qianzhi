"""Celery 任务定义。"""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "qianzhi",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,
    task_soft_time_limit=240,
)

# 显式导入任务模块，确保任务被注册
from app.tasks import harness_rsi_tasks, knowledge_tasks  # noqa: F401, E402
