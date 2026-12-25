# 日志架构设计

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

日志中的数据分级、Secret/Token/CDP/Viewer统一脱敏、安全审计与普通运行日志分离、SIEM和审计停写策略见[整体安全技术架构](PLATFORM_SECURITY_ARCHITECTURE.md)。本文的文件轮换方案不能替代安全审计的防篡改与权限要求。

## 概述

本文档描述千智平台后端的日志架构设计，包括日志分类、目录结构、文件轮换策略等。

## 目录结构

```
backend/logs/
├── {YYYY-MM-DD}/           # 按日期分目录
│   ├── api.{index}.log     # API 服务日志
│   ├── agent.{index}.log   # 智能体系统日志
│   ├── workflow.{index}.log # 工作流引擎日志
│   ├── knowledge.{index}.log # 知识库 RAG 日志
│   ├── model.{index}.log   # 模型调用日志
│   ├── db.{index}.log      # 数据库操作日志
│   ├── integration.{index}.log # 第三方集成日志
│   ├── celery.{index}.log  # 后台任务日志
│   ├── service.{index}.log # 通用业务服务日志
│   ├── error.{index}.log   # 错误日志（所有服务）
│   └── app.{index}.log     # 全量日志
└── {YYYY-MM-DD-1}/         # 历史日期目录
    └── ...
```

## 服务分类

| 服务名 | 模块前缀 | 说明 |
|--------|----------|------|
| `api` | `app.api`, `main` | API 路由层 |
| `agent` | `app.core.agent`, `app.services.agent`, `app.services.workspace_agent`, `app.services.agent_chat_handlers` | 智能体系统 |
| `workflow` | `app.core.workflow`, `app.core.nodes`, `app.services.workflow`, `app.services.checkpoint`, `app.services.workflow_trace` | 工作流引擎 |
| `knowledge` | `app.core.rag`, `app.services.knowledge`, `app.tasks.knowledge` | 知识库 RAG 系统 |
| `model` | `app.core.model`, `app.services.model` | 模型 Provider 调用 |
| `db` | `app.db`, `app.repositories`, `app.models` | 数据库操作 |
| `integration` | `app.services.dingtalk`, `app.services.feishu`, `app.services.gmail`, `app.services.integration` | 第三方集成 |
| `celery` | `celery` | 后台任务 |
| `service` | `app.services` | 通用业务服务（兜底） |
| `error` | 所有服务 | 仅 ERROR 及以上级别 |
| `app` | 所有服务 | 全量日志 |

## 文件命名规则

格式：`{service}.{index}.log`

示例：
- `api.1.log` - API 服务第 1 个日志文件
- `workflow.2.log` - 工作流引擎第 2 个日志文件

## 文件轮换策略

### 触发条件
1. **日期变更** - 跨天时自动创建新的日期目录
2. **大小超限** - 单个日志文件达到 50MB 时自动递增序号

### 轮换规则
- 单个日志文件最大：**50MB**
- 每天每服务最多保留：**10 个备份文件**
- 日志保留期：**最近 7 天**
- 序号循环复用：达到 10 后回到 1

### 自动清理
- 每天第一次写日志时自动清理超过 7 天的旧日志目录
- 清理操作只删除日期目录及其内容，不影响当天日志

## 日志格式

### 标准格式
```
{timestamp} | {level:8s} | [{service:12s}] | {module}:{line} | {message}
```

### 示例
```
2026-08-03 14:30:45.123 | INFO     | [api         ] | main:42 | Qianzhi API starting
2026-08-03 14:30:45.234 | DEBUG    | [workflow    ] | app.core.workflow.planner:156 | Generating execution plan
2026-08-03 14:30:46.789 | ERROR    | [agent       ] | app.core.agent.runtime:234 | Agent execution failed: timeout
```

### 字段说明
- `timestamp` - 北京时间（UTC+8），格式：`YYYY-MM-DD HH:MM:SS.sss`
- `level` - 日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL）
- `service` - 服务分类标签
- `module` - 模块完整名称
- `line` - 行号
- `message` - 日志消息内容

## 控制台输出

控制台输出带颜色标识：
- `DEBUG` - 青色
- `INFO` - 绿色
- `WARNING` - 黄色
- `ERROR` - 红色
- `CRITICAL` - 紫色

## 使用方式

### 获取 Logger

```python
from app.libs.logging import get_logger

logger = get_logger(__name__)

logger.debug("Debug message")
logger.info("Info message")
logger.warning("Warning message")
logger.error("Error message")
logger.critical("Critical message")
```

### 日志会自动分类

根据模块名称自动识别服务分类，无需手动指定。例如：
- `app.api.v1.workflow` → 输出到 `api` 日志
- `app.core.agent.runtime` → 输出到 `agent` 日志
- `app.services.workflow` → 输出到 `workflow` 日志

## 配置参数

在 `app/libs/logging.py` 中可调整以下参数：

```python
MAX_BYTES = 50 * 1024 * 1024        # 单个日志文件最大 50MB
BACKUP_COUNT_PER_DAY = 10           # 每天每服务最多 10 个备份
RETENTION_DAYS = 7                  # 保留最近 7 天日志
```

## 第三方库日志

为减少噪音，以下第三方库日志级别设为 WARNING：
- `httpx`
- `httpcore`
- `uvicorn.access`
- `sqlalchemy.engine`

## 注意事项

1. **时区** - 所有日志时间使用北京时间（UTC+8）
2. **编码** - 日志文件使用 UTF-8 编码
3. **性能** - 日志同步写入，生产环境可考虑异步方案（当前架构暂不需要）
4. **分布式** - 当前设计为单进程/多进程共享目录，分布式环境需额外考虑（当前架构暂不需要）
