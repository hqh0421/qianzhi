"""Datetime 节点处理器。

获取当前时间，按指定格式和时区输出格式化的日期时间字符串。
输出纯文本（非时间戳），支持上游节点引用。
"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.libs.logging import get_logger

logger = get_logger("nodes.datetime")

# 预定义格式模板，catalog select 的 value 直接就是 strftime 格式
FORMAT_PRESETS = {
    "%Y-%m-%d %H:%M:%S": "2025-01-15 14:30:00",
    "%Y-%m-%d %H:%M": "2025-01-15 14:30",
    "%Y-%m-%d": "2025-01-15",
    "%Y/%m/%d": "2025/01/15",
    "%Y年%m月%d日 %H:%M:%S": "2025年01月15日 14:30:00",
    "%Y年%m月%d日": "2025年01月15日",
    "%H:%M:%S": "14:30:00",
    "%H:%M": "14:30",
    "%Y-%m-%dT%H:%M:%S": "2025-01-15T14:30:00",
}


class DatetimeNodeHandler(BaseNodeHandler):
    node_type = "datetime"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        config = self.resolved_config(context)
        format_string = config.get("format") or "%Y-%m-%d %H:%M:%S"
        timezone_name = config.get("timezone") or "Asia/Shanghai"

        node_title = context.node.get("title", "日期时间")

        # 解析时区
        try:
            tz = UTC if timezone_name == "UTC" else ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, Exception):
            tz = ZoneInfo("Asia/Shanghai")
            timezone_name = "Asia/Shanghai"

        now = datetime.now(tz)

        # 格式化输出
        try:
            datetime_string = now.strftime(format_string)
        except Exception:
            format_string = "%Y-%m-%d %H:%M:%S"
            datetime_string = now.strftime(format_string)

        logger.info("[datetime] 执行完成: format=%s tz=%s result=%s", format_string, timezone_name, datetime_string)

        # 设置变量供下游引用
        context.variables["datetime"] = datetime_string
        context.variables[f"{context.node['id']}_datetime"] = datetime_string

        # 简洁输出：只显示格式化后的时间
        output = (
            f"## {node_title}\n\n"
            f"**时区**: {timezone_name}\n\n"
            f"**时间**: `{datetime_string}`"
        )

        return NodeExecutionResult(
            status="succeeded",
            output=output,
            inputs={"format": format_string, "timezone": timezone_name},
            outputs={"datetime": datetime_string},
        )
