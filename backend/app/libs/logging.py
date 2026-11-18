"""统一日志配置。

日志架构设计：
  - 目录结构：logs/{YYYY-MM-DD}/{service}.{index}.log
  - 按日期分目录，每天一个独立目录
  - 每个服务独立日志文件，带服务标签
  - 单个日志文件最大 50MB，超过后序号递增（service.1.log, service.2.log）
  - 保留最近 7 天的日志

服务分类：
  - api          - API 路由层
  - agent        - 智能体系统
  - workflow     - 工作流引擎
  - knowledge    - 知识库 RAG 系统
  - model        - 模型 Provider 调用
  - db           - 数据库操作
  - integration  - 第三方集成
  - celery       - 后台任务
  - service      - 通用业务服务
  - error        - 仅 ERROR 及以上（所有服务）
  - app          - 全量日志

日志格式：
  {timestamp} | {level:8s} | [{service}] | {module}:{line} | {message}
"""

import json
import logging
import logging.handlers
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

# 北京时间 UTC+8
TZ_BEIJING = timezone(timedelta(hours=8))

# 日志根目录
LOG_DIR = Path(__file__).resolve().parent.parent.parent / "logs"

# 单个日志文件最大 50MB
MAX_BYTES = 50 * 1024 * 1024

# 每天最多保留 10 个备份文件
BACKUP_COUNT_PER_DAY = 10

# 保留最近 7 天的日志
RETENTION_DAYS = 7

# 服务分类映射
SERVICE_CONFIG = {
    "api": {
        "prefixes": ["app.api", "main"],
        "description": "API 路由层",
    },
    "agent": {
        "prefixes": [
            "app.core.agent", "app.services.agent", "app.services.workspace_agent",
            "app.services.agent_chat_handlers",
        ],
        "description": "智能体系统",
    },
    "workflow": {
        "prefixes": [
            "app.core.workflow", "app.core.nodes", "app.services.workflow",
            "app.core.rag", "app.api", "app.tasks",
        ],
        "description": "工作流引擎",
    },
    "knowledge": {
        "prefixes": ["app.core.rag", "app.services.knowledge", "app.tasks.knowledge"],
        "description": "知识库 RAG 系统",
    },
    "model": {
        "prefixes": ["app.core.model", "app.services.model"],
        "description": "模型 Provider 调用",
    },
    "db": {
        "prefixes": ["app.db", "app.repositories", "app.models"],
        "description": "数据库操作",
    },
    "integration": {
        "prefixes": ["app.services.dingtalk", "app.services.feishu", "app.services.gmail", "app.services.integration"],
        "description": "第三方集成",
    },
    "celery": {
        "prefixes": ["celery"],
        "description": "后台任务",
    },
    "service": {
        "prefixes": ["app.services"],  # 兜底，其他服务
        "description": "通用业务服务",
    },
}


def configure_stdio_utf8() -> None:
    """Best-effort UTF-8 stdio configuration for stable Chinese I/O on Windows/Linux."""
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
    """获取北京时间格式的时间戳。"""
    return datetime.now(TZ_BEIJING).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def beijing_date_str() -> str:
    """获取北京时间的日期字符串，用于目录命名。"""
    return datetime.now(TZ_BEIJING).strftime("%Y-%m-%d")


def get_service_for_logger(logger_name: str) -> str:
    """根据 logger 名称确定对应的服务分类。"""
    for service, config in SERVICE_CONFIG.items():
        for prefix in config["prefixes"]:
            if logger_name.startswith(prefix) or logger_name == prefix:
                return service
    return "service"


class DateIndexedRotatingFileHandler(logging.FileHandler):
    """按日期目录 + 序号轮换的日志 Handler。

    目录结构：logs/{YYYY-MM-DD}/{service}.{index}.log
    示例：logs/2026-08-03/api.1.log, logs/2026-08-03/api.2.log
    """

    def __init__(
        self,
        service_name: str,
        log_dir: Path,
        max_bytes: int = MAX_BYTES,
        backup_count: int = BACKUP_COUNT_PER_DAY,
        encoding: str = "utf-8",
    ):
        self.service_name = service_name
        self.log_dir = log_dir
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self.current_date = beijing_date_str()
        self.current_index = 1

        # 初始化文件
        filename = self._get_current_filename()
        super().__init__(filename, mode="a", encoding=encoding)

    def _get_date_dir(self, date_str: Optional[str] = None) -> Path:
        """获取日期目录路径。"""
        date_str = date_str or self.current_date
        return self.log_dir / date_str

    def _get_filename_pattern(self) -> str:
        """获取日志文件名匹配模式。"""
        return rf"^{re.escape(self.service_name)}\.(\d+)\.log$"

    def _scan_existing_files(self, date_str: Optional[str] = None) -> List[Tuple[int, Path]]:
        """扫描指定日期目录下的现有日志文件，返回 (序号, 文件路径) 列表。"""
        date_dir = self._get_date_dir(date_str)
        if not date_dir.exists():
            return []

        pattern = re.compile(self._get_filename_pattern())
        files = []
        for file_path in date_dir.iterdir():
            if file_path.is_file():
                match = pattern.match(file_path.name)
                if match:
                    index = int(match.group(1))
                    files.append((index, file_path))

        # 按序号排序
        files.sort(key=lambda x: x[0])
        return files

    def _get_current_filename(self) -> Path:
        """获取当前应该写入的日志文件路径。"""
        date_dir = self._get_date_dir()
        date_dir.mkdir(parents=True, exist_ok=True)

        existing_files = self._scan_existing_files()

        if not existing_files:
            # 没有现有文件，从序号 1 开始
            self.current_index = 1
        else:
            # 检查最大序号的文件大小
            max_index, last_file = existing_files[-1]
            if last_file.exists() and last_file.stat().st_size < self.max_bytes:
                # 文件还没满，继续写
                self.current_index = max_index
            else:
                # 文件已满，递增序号
                self.current_index = max_index + 1
                # 检查是否超过备份数量限制
                if self.current_index > self.backup_count:
                    self.current_index = 1  # 循环复用（保留最近的 backup_count 个）

        return date_dir / f"{self.service_name}.{self.current_index}.log"

    def _should_rotate(self) -> bool:
        """检查是否需要轮换（日期变更或文件大小超限）。"""
        # 检查日期是否变更
        new_date = beijing_date_str()
        if new_date != self.current_date:
            return True

        # 检查文件大小
        try:
            if self.stream and os.path.exists(self.baseFilename):
                stat = os.stat(self.baseFilename)
                if stat.st_size >= self.max_bytes:
                    return True
        except Exception:
            pass

        return False

    def _do_rotate(self) -> None:
        """执行轮换操作。"""
        # 关闭当前文件
        if self.stream:
            self.stream.close()
            self.stream = None

        # 更新日期
        new_date = beijing_date_str()
        date_changed = new_date != self.current_date
        self.current_date = new_date

        # 获取新文件名
        self.baseFilename = str(self._get_current_filename())

        # 清理旧日志
        if date_changed:
            self._cleanup_old_logs()

        # 重新打开文件
        self.stream = self._open()

    def _cleanup_old_logs(self) -> None:
        """清理超过保留期的旧日志目录。"""
        try:
            if not self.log_dir.exists():
                return

            # 获取所有日期目录
            date_dirs = []
            for dir_path in self.log_dir.iterdir():
                if dir_path.is_dir():
                    # 尝试解析日期目录名
                    try:
                        dir_date = datetime.strptime(dir_path.name, "%Y-%m-%d").date()
                        date_dirs.append((dir_date, dir_path))
                    except ValueError:
                        continue

            # 按日期排序
            date_dirs.sort(key=lambda x: x[0], reverse=True)

            # 保留最近 RETENTION_DAYS 天的日志
            cutoff_date = datetime.now(TZ_BEIJING).date() - timedelta(days=RETENTION_DAYS)
            for dir_date, dir_path in date_dirs:
                if dir_date < cutoff_date:
                    try:
                        # 删除目录及其内容
                        import shutil
                        shutil.rmtree(dir_path)
                    except Exception:
                        pass

        except Exception:
            pass

    def emit(self, record: logging.LogRecord) -> None:
        """发出日志记录，必要时轮换文件。"""
        try:
            if self._should_rotate():
                self._do_rotate()
        except Exception:
            self.handleError(record)

        super().emit(record)


class ServiceAwareFormatter(logging.Formatter):
    """带服务标签的日志格式化器。"""

    def __init__(self, service_name: Optional[str] = None):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        timestamp = beijing_timestamp()

        # 确定服务名
        service = self.service_name
        if service is None:
            service = getattr(record, "service_name", get_service_for_logger(record.name))

        # 构建消息
        msg = record.getMessage()
        if record.exc_info and record.exc_info[1]:
            msg += f"\n{self.formatException(record.exc_info)}"

        return f"{timestamp} | {record.levelname:8s} | [{service:12s}] | {record.name}:{record.lineno} | {msg}"


class ColorFormatter(logging.Formatter):
    """带颜色的控制台格式化器。"""

    COLORS = {
        "DEBUG": "\033[36m",
        "INFO": "\033[32m",
        "WARNING": "\033[33m",
        "ERROR": "\033[31m",
        "CRITICAL": "\033[35m",
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        reset = self.RESET
        timestamp = beijing_timestamp()
        service = get_service_for_logger(record.name)
        msg = record.getMessage()
        if record.exc_info and record.exc_info[1]:
            msg += f"\n{self.formatException(record.exc_info)}"
        return (
            f"{color}{timestamp} | {record.levelname:8s} | [{service:12s}] "
            f"| {record.name}:{record.lineno} | {msg}{reset}"
        )


class ServiceFilter(logging.Filter):
    """按服务过滤的日志过滤器。"""

    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        record.service_name = self.service_name
        return get_service_for_logger(record.name) == self.service_name


def setup_logging(level: str = "INFO") -> None:
    """初始化全局日志配置。"""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.handlers.clear()

    # 创建日志根目录
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 控制台 handler（带颜色）
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(ColorFormatter())
    root.addHandler(console)

    # 2. 全量日志文件（app）
    app_handler = DateIndexedRotatingFileHandler("app", LOG_DIR)
    app_handler.setFormatter(ServiceAwareFormatter("app"))
    root.addHandler(app_handler)

    # 3. 按服务分文件
    for service_name in SERVICE_CONFIG.keys():
        handler = DateIndexedRotatingFileHandler(service_name, LOG_DIR)
        handler.setFormatter(ServiceAwareFormatter(service_name))
        handler.addFilter(ServiceFilter(service_name))
        root.addHandler(handler)

    # 4. 错误日志单独文件（所有服务的 ERROR 及以上）
    error_handler = DateIndexedRotatingFileHandler("error", LOG_DIR)
    error_handler.setFormatter(ServiceAwareFormatter())  # 动态服务名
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


def get_service_logger(service_name: str, module_name: str) -> logging.Logger:
    """获取指定服务的 logger（可选，用于显式指定服务）。"""
    logger = logging.getLogger(module_name)
    # 不直接修改 logger，而是通过 filter 在 handler 层处理
    return logger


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
