"""Wait 等待节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class WaitNodeHandler(BaseNodeHandler):
    node_type = "wait"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import asyncio

        config = self.resolved_config(context)
        time_value = float(config.get("timeValue", 10))
        time_unit = str(config.get("timeUnit", "seconds")).lower()
        multipliers = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400}
        seconds = time_value * multipliers.get(time_unit, 1)

        max_seconds = 300
        if seconds > max_seconds:
            seconds = max_seconds

        await asyncio.sleep(seconds)

        return NodeExecutionResult(
            output=f"## {context.node['title']}\n\n等待了 {time_value} {time_unit}。",
            outputs={"waitDuration": int(seconds * 1000), "status": "completed"},
        )
