"""Declarative schedule trigger node."""

from __future__ import annotations

import json

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class ScheduleTriggerNodeHandler(BaseNodeHandler):
    node_type = "schedule_trigger"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        payload = dict(context.variables)
        output = json.dumps(payload, ensure_ascii=False) if payload else context.user_input
        return NodeExecutionResult(
            output=output,
            inputs={"displayInputs": payload},
            outputs={"output": output, **payload} if payload else {"output": output},
        )
