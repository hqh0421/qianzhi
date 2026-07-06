"""统一日志配置。

日志输出：
  - 控制台（带颜色，开发用）
  - backend/logs/ 下按服务分文件：
      app.log          — 全量日志
      api.log          — API 路由层
      service.log      — 业务服务层
      model.log        — 模型 Provider 调用
      db.log           — 数据库操作
      error.log        — 仅 ERROR 及以上
"""

import logging
import logging.handlers
import json
import os
import sys
from datetime import datetime, timezone, timedelta

# 北京时间 UTC+8
TZ_BEIJING = timezone(timedelta(hours=8))
from pathlib import Path

# 日志目录
LOG_DIR = Path(__file__).resolve().parent.parent.parent / "logs"

# 服务名 -> 日志文件映射
SERVICE_LOG_MAP = {
    "api":       "api.log",
    "service":   "service.log",
    "model":     "model.log",
    "db":        "db.log",
    "celery":    "celery.log",
    "seed":      "service.log",
}

# 每个文件最大 10MB，保留 5 个备份
MAX_BYTES = 10 * 1024 * 1024
BACKUP_COUNT = 5


def configure_stdio_utf8() -> None:
    """Best-effort UTF-8 stdio configuration for stable Chinese I/O on Windows/Linux.

    This keeps source/log files, terminal output, and interactive stdin/stdout
    on the same UTF-8 baseline as much as the host runtime allows.
    """
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    for stream_name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                continue


def beijing_timestamp() -> str:
    return datetime.now(TZ_BEIJING).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


class ColorFormatter(logging.Formatter):
    """带颜色的控制台格式。"""

    COLORS = {
        "DEBUG":     "\033[36m",
        "INFO":      "\033[32m",
        "WARNING":   "\033[33m",
        "ERROR":     "\033[31m",
        "CRITICAL":  "\033[35m",
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        reset = self.RESET
        timestamp = beijing_timestamp()
        module = record.name.split(".")[-1]
        line = record.lineno
        msg = record.getMessage()
        if record.exc_info and record.exc_info[1]:
            msg += f"\n{self.formatException(record.exc_info)}"
        return f"{color}{timestamp} | {record.levelname:8s} | {module}:{line} | {msg}{reset}"


class FileFormatter(logging.Formatter):
    """文件格式（无颜色，含完整模块路径）。"""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = beijing_timestamp()
        msg = record.getMessage()
        if record.exc_info and record.exc_info[1]:
            msg += f"\n{self.formatException(record.exc_info)}"
        return f"{timestamp} | {record.levelname:8s} | {record.name}:{record.lineno} | {msg}"


class ServiceFilter(logging.Filter):
    """按 logger 名称前缀过滤，决定日志写入哪个文件。"""

    def __init__(self, service_prefix: str):
        super().__init__()
        self.prefix = service_prefix

    def filter(self, record: logging.LogRecord) -> bool:
        return record.name.startswith(self.prefix) or record.name == self.prefix


def setup_logging(level: str = "INFO") -> None:
    """初始化全局日志配置。"""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.handlers.clear()

    # 创建日志目录
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 控制台 handler（带颜色）
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(ColorFormatter())
    root.addHandler(console)

    # 2. 全量日志文件
    app_handler = logging.handlers.RotatingFileHandler(
        LOG_DIR / "app.log", maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8",
    )
    app_handler.setFormatter(FileFormatter())
    root.addHandler(app_handler)

    # 3. 按服务分文件
    for service_prefix, filename in SERVICE_LOG_MAP.items():
        handler = logging.handlers.RotatingFileHandler(
            LOG_DIR / filename, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8",
        )
        handler.setFormatter(FileFormatter())
        handler.addFilter(ServiceFilter(service_prefix))
        root.addHandler(handler)

    # 4. 错误日志单独文件
    error_handler = logging.handlers.RotatingFileHandler(
        LOG_DIR / "error.log", maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8",
    )
    error_handler.setFormatter(FileFormatter())
    error_handler.setLevel(logging.ERROR)
    root.addHandler(error_handler)

    # 降低第三方库噪音
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """获取模块专属 logger。"""
    return logging.getLogger(name)


def safe_log_preview(value, limit: int = 300) -> str:
    """Return a compact, bounded preview for structured log fields."""
    try:
        if isinstance(value, (dict, list, tuple)):
            text = json.dumps(value, ensure_ascii=False, default=str)
        else:
            text = str(value)
    except Exception:
        text = repr(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "..."
