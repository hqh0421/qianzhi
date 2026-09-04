"""Host-supplied memory/skills and bounded tool observations, without filesystem access."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy

from pydantic import BaseModel, Field

from app.core.agent.framework.lifecycle import active_lifecycle
from app.core.agent.framework.middleware import AgentMiddleware
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class ContextReadInput(BaseModel):
    name: str
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=4000, ge=1, le=8000)


class ContextMiddleware(AgentMiddleware):
    """Contents must already be authorized by the host for this Agent's scope."""

    name = "context"

    def __init__(self, *, memory: str = "", skills: dict[str, str] | None = None, max_tool_chars: int = 8000):
        if max_tool_chars < 1000:
            raise ValueError("max_tool_chars must be at least 1000")
        self.memory = memory
        self.skills = dict(skills or {})
        self.max_tool_chars = max_tool_chars
        self.configuration_key = hashlib.sha256(json.dumps(
            [memory, self.skills, max_tool_chars], sort_keys=True,
        ).encode()).hexdigest()

        async def read(payload, _session):
            scope = active_lifecycle.get()
            artifacts = scope.state["extra"].get("context_artifacts", {}) if scope else {}
            name = payload["name"]
            text = self.skills.get(name, artifacts.get(name))
            if text is None:
                return AgentToolExecutionResult(ok=False, summary="Context resource not found")
            start, limit = payload["offset"], payload["limit"]
            return AgentToolExecutionResult(ok=True, summary=text[start:start + limit], data={
                "name": name, "offset": start, "totalChars": len(text), "hasMore": start + limit < len(text),
            })

        self.tools = [AgentToolDefinition(
            name="read_agent_context", title="读取已授权上下文", description="按名称分页读取 Skill 或归档工具结果。",
            category="harness", input_model=ContextReadInput, executor=read, defer_loading=False,
        )]

    async def on_model_request(self, context, request):
        payload = deepcopy(request)
        marker = "<qianzhi_harness_context>"
        messages = [m for m in payload["messages"] if not (
            m.get("role") == "system" and str(m.get("content", "")).startswith(marker)
        )]
        # Scope is inherited by child tool execution; do not advertise unavailable tools.
        visible = {t["function"]["name"] for t in payload.get("tools") or []}
        if "read_agent_context" not in visible:
            return payload
        prompt = self.memory
        if self.skills:
            prompt += "\n可按需通过 read_agent_context 读取 Skills：" + ", ".join(sorted(self.skills))
        if prompt:
            messages.insert(1 if messages and messages[0].get("role") == "system" else 0, {
                "role": "system", "content": marker + "\n" + prompt,
            })
        scope = active_lifecycle.get()
        for message in messages:
            content = message.get("content")
            if message.get("role") != "tool" or not isinstance(content, str) or len(content) <= self.max_tool_chars:
                continue
            key = "artifact_" + hashlib.sha256(content.encode()).hexdigest()[:24]
            if scope:
                scope.state["extra"].setdefault("context_artifacts", {})[key] = content
            message["content"] = json.dumps({
                "truncated": True, "preview": content[:self.max_tool_chars // 2],
                "contextResource": key, "totalChars": len(content),
                "instruction": "Use read_agent_context for the full observation before relying on omitted fields.",
            }, ensure_ascii=False)
        payload["messages"] = messages
        return payload
