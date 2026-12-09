"""独立 worker 进程入口（V30-WP-03-2，v3.0）：工作流持久队列执行器。

命令：python -m app.workers.workflow_worker
（compose workflow-worker service 复用 backend 镜像、不同启动命令）
"""
