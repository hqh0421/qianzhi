"""Notify 通知节点处理器（Slack/Gmail/WeCom/Discord/Email）。"""

from __future__ import annotations

from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class NotifyNodeHandler(BaseNodeHandler):
    """通知基类，实际通知渠道子类重写。"""
    node_type = "notify"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import httpx

        config = self.resolved_config(context)
        message = config.get("message", "") or config.get("content", "") or context.user_input
        recipient = str(config.get("recipient") or config.get("webhookUrl") or config.get("url") or "").strip()
        if not recipient:
            error = f"{context.node['title']}：未配置接收目标或 webhookUrl，通知未发送。"
            return NodeExecutionResult(
                status="failed",
                output=error,
                inputs=context.inputs,
                outputs={"sent": False, "channel": self.node_type},
                error=error,
            )
        if not recipient.lower().startswith(("http://", "https://")):
            error = f"{context.node['title']}：当前仅支持 webhook URL 发送，未接入 {self.node_type} OAuth/SMTP 凭据链路。"
            return NodeExecutionResult(
                status="failed",
                output=error,
                inputs=context.inputs,
                outputs={"sent": False, "channel": self.node_type, "recipient": recipient},
                error=error,
            )

        payload = self._build_payload(str(message), config)
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                response = await client.post(recipient, json=payload)
            if response.status_code >= 400:
                error = f"{context.node['title']}：通知发送失败，HTTP {response.status_code}：{response.text[:300]}"
                return NodeExecutionResult(
                    status="failed",
                    output=error,
                    inputs=context.inputs,
                    outputs={"sent": False, "status": response.status_code, "channel": self.node_type},
                    error=error,
                )
            output = f"{context.node['title']}：通知已发送。\n\n{str(message)[:200]}"
            return NodeExecutionResult(
                output=output,
                inputs=context.inputs,
                outputs={"sent": True, "status": response.status_code, "channel": self.node_type},
            )
        except httpx.HTTPError as exc:
            error = f"{context.node['title']}：通知请求失败：{str(exc)[:300]}"
            return NodeExecutionResult(
                status="failed",
                output=error,
                inputs=context.inputs,
                outputs={"sent": False, "channel": self.node_type},
                error=error,
            )

    def _build_payload(self, message: str, config: dict[str, Any]) -> dict[str, Any]:
        payload = config.get("payload")
        if isinstance(payload, dict):
            return payload
        if self.node_type in {"slack", "discord"}:
            return {"text": message}
        if self.node_type == "wecom":
            return {"msgtype": "text", "text": {"content": message}}
        return {"text": message, "message": message}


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
