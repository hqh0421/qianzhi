"""Datetime 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class DatetimeNodeHandler(BaseNodeHandler):
    node_type = "datetime"

    TIMEZONE_OFFSETS = {"utc": 0, "beijing": 8, "tokyo": 9, "newyork": -5, "london": 0}

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        config = self.resolved_config(context)
        format_type = config.get("format") or "%Y-%m-%d %H:%M:%S"
        timezone_name = config.get("timezone") or "Asia/Shanghai"

        if format_type == "custom":
            format_string = config.get("customFormat", "%Y-%m-%d %H:%M:%S") or "%Y-%m-%d %H:%M:%S"
        else:
            format_string = format_type

        timezone_aliases = {
            "utc": "UTC", "beijing": "Asia/Shanghai", "tokyo": "Asia/Tokyo",
            "newyork": "America/New_York", "london": "Europe/London",
        }
        resolved_timezone_name = timezone_aliases.get(str(timezone_name), str(timezone_name))
        try:
            tz = UTC if resolved_timezone_name == "UTC" else ZoneInfo(resolved_timezone_name)
        except ZoneInfoNotFoundError:
            return NodeExecutionResult(status="failed", output=f"Invalid timezone: {timezone_name}", error=f"Invalid timezone: {timezone_name}")

        now = datetime.now(tz)
        try:
            datetime_string = now.strftime(format_string)
        except Exception:
            format_string = "%Y-%m-%d %H:%M:%S"
            datetime_string = now.strftime(format_string)

        timestamp = int(now.timestamp())
        context.variables["datetime"] = datetime_string
        context.variables["timestamp"] = timestamp
        context.variables[f"{context.node['id']}_datetime"] = datetime_string
        context.variables[f"{context.node['id']}_timestamp"] = timestamp

        output = (
            f"## {context.node['title']}\n\n"
            f"**时区**: {timezone_name.title()}\n\n"
            f"**日期时间**: `{datetime_string}`\n\n"
            f"**时间戳**: `{timestamp}`"
        )
        return NodeExecutionResult(output=output, inputs={"format": format_string, "timezone": timezone_name}, outputs={"datetime": datetime_string, "timestamp": timestamp})
