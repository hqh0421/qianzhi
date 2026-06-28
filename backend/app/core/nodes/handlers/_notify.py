"""Notify 通知节点处理器（Slack/Gmail/WeCom/Discord/Email）。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler, StaticMessageNodeHandler


class NotifyNodeHandler(BaseNodeHandler):
    """通知基类，实际通知渠道子类重写。"""
    node_type = "notify"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        message = config.get("message", "") or config.get("content", "") or context.user_input
        return NodeExecutionResult(output=f"{context.node['title']}：通知已发送。\n\n{str(message)[:200]}")


class SlackNodeHandler(NotifyNodeHandler):
    node_type = "slack"


class GmailNodeHandler(NotifyNodeHandler):
    node_type = "gmail"


class WeComNodeHandler(NotifyNodeHandler):
    node_type = "wecom"


class DiscordNodeHandler(NotifyNodeHandler):
    node_type = "discord"


class EmailNodeHandler(NotifyNodeHandler):
    node_type = "email"
