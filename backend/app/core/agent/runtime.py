"""Agent runtime with LLM Tool Calling support.

对齐 Sim 的 agentic tool calling 模式：
1. 将 ToolRegistry 的工具 schema 注入 OpenAI tools 参数
2. 模型输出标准 tool_calls（框架保证 JSON 合法）
3. 执行工具 → 结果回灌 → 继续下一轮（最多 maxSteps 轮）
4. 规则 fallback：模型不可用或无 tool_calls 时走旧路径
"""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tools import create_default_agent_tool_registry
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.agent_runtime import AgentRuntimeRunRequest, AgentRuntimeRunResponse, AgentRuntimeToolCall

logger = get_logger("agent.runtime")


def _build_openai_tools(registry) -> list[dict]:
    """将 ToolRegistry 转为 OpenAI tools 参数格式。"""
    tools = []
    for tool_def in registry.list():
        schema = tool_def.input_model.model_json_schema()
        # 去掉 Pydantic 的 title/description 冗余字段，对齐 OpenAI 格式
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        # 移除 workflow_id 和 dryRun（由运行时自动注入）
        for key in ("workflow_id", "workflowId", "dry_run", "dryRun"):
            properties.pop(key, None)
            if key in required:
                required.remove(key)
        tools.append({
            "type": "function",
            "function": {
                "name": tool_def.name,
                "description": tool_def.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        })
    return tools


class AgentRuntime:
    """Runs an agentic loop: model → tool_calls → execute → feed back → repeat."""

    async def run(
        self,
        request: AgentRuntimeRunRequest,
        *,
        model_config=None,
        session: AsyncSession | None = None,
    ) -> AgentRuntimeRunResponse:
        model_name = request.model or (model_config.model if model_config else "mock-agent")
        messages = [message.model_dump() for message in request.messages]

        registry = create_default_agent_tool_registry()
        openai_tools = _build_openai_tools(registry)
        logger.info(
            "Agent runtime start: workflow=%s model=%s messages=%d tools=%d maxSteps=%d",
            request.workflow_id or "",
            model_name,
            len(messages),
            len(openai_tools),
            request.max_steps,
        )

        # ── 多步 tool calling 循环 ──
        all_tool_calls: list[AgentRuntimeToolCall] = []
        all_errors: list[str] = []
        total_tokens = {"prompt": 0, "completion": 0, "total": 0}
        last_content = ""

        for step in range(request.max_steps):
            logger.info(
                "Agent runtime model step start: workflow=%s step=%d/%d messages=%d",
                request.workflow_id or "",
                step + 1,
                request.max_steps,
                len(messages),
            )
            # 调用模型（带 tools）
            content, tokens, api_tool_calls = await self._call_model(
                messages, model_name, model_config, openai_tools
            )
            last_content = content
            for k in total_tokens:
                total_tokens[k] += tokens.get(k, 0)
            logger.info(
                "Agent runtime model step done: workflow=%s step=%d contentLen=%d toolCalls=%s tokens=%s content=%s",
                request.workflow_id or "",
                step + 1,
                len(content or ""),
                [call.get("name") for call in (api_tool_calls or [])],
                tokens,
                safe_log_preview(content),
            )

            # 如果模型返回了 tool_calls，执行它们
            if api_tool_calls:
                # 将 assistant 消息（含 tool_calls）加入 messages
                assistant_msg: dict[str, Any] = {"role": "assistant", "content": content or ""}
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"], ensure_ascii=False)},
                    }
                    for tc in api_tool_calls
                ]
                messages.append(assistant_msg)

                # 执行每个 tool call
                for tc in api_tool_calls[: request.max_steps - step]:
                    name = tc["name"]
                    arguments = tc["arguments"]
                    if request.workflow_id and "workflowId" not in arguments and "workflow_id" not in arguments:
                        arguments["workflowId"] = request.workflow_id

                    logger.info(
                        "Agent runtime tool start: workflow=%s step=%d tool=%s args=%s",
                        request.workflow_id or "",
                        step + 1,
                        name,
                        safe_log_preview(arguments),
                    )
                    result = await registry.execute(name, arguments, session=session)
                    result_dict = result.to_dict()
                    logger.info(
                        "Agent runtime tool done: workflow=%s step=%d tool=%s ok=%s summary=%s result=%s",
                        request.workflow_id or "",
                        step + 1,
                        name,
                        result.ok,
                        safe_log_preview(result.summary),
                        safe_log_preview(result_dict),
                    )
                    all_tool_calls.append(AgentRuntimeToolCall(name=name, arguments=arguments, result=result_dict))

                    # 将 tool 结果加入 messages
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result_dict, ensure_ascii=False),
                    })

                    if not result.ok:
                        all_errors.extend(result.errors or [result.summary])
                        break

                # 如果有错误，停止循环
                if all_errors:
                    break
            else:
                # 模型没有返回 tool_calls，循环结束
                break

        # ── 构建结果 ──
        structured = self._extract_structured(last_content)
        if all_tool_calls and "toolCalls" not in structured:
            structured["toolCalls"] = [call.model_dump(by_alias=True) for call in all_tool_calls]
        status = "failed" if all_errors else "succeeded"
        summary = last_content.strip() or self._fallback_content(all_tool_calls, all_errors)
        logger.info(
            "Agent runtime finished: workflow=%s status=%s toolCalls=%d errors=%d tokens=%s summary=%s",
            request.workflow_id or "",
            status,
            len(all_tool_calls),
            len(all_errors),
            total_tokens,
            safe_log_preview(summary),
        )

        return AgentRuntimeRunResponse(
            content=summary,
            status=status,
            model=model_name,
            tokens=total_tokens,
            toolCalls=all_tool_calls,
            structured=structured,
            errors=all_errors,
        )

    async def _call_model(
        self,
        messages: list[dict],
        model_name: str,
        model_config,
        tools: list[dict] | None = None,
    ) -> tuple[str, dict[str, int], list[dict] | None]:
        """调用模型，返回 (content, tokens, tool_calls)。"""
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            provider = create_provider(model_config.provider_id, model_config.base_url, model_config.api_key)
            response = await provider.chat_completion(
                model=model_name,
                messages=messages,
                temperature=model_config.temperature,
                max_tokens=model_config.max_tokens,
                tools=tools,
            )
            return response.text, {
                "prompt": response.input_tokens,
                "completion": response.output_tokens,
                "total": response.input_tokens + response.output_tokens,
            }, response.tool_calls

        provider = create_provider("mock", "local://mock", "")
        response = await provider.chat_completion(model=model_name, messages=messages)
        return response.text, {
            "prompt": response.input_tokens,
            "completion": response.output_tokens,
            "total": response.input_tokens + response.output_tokens,
        }, response.tool_calls

    def _extract_structured(self, content: str) -> dict[str, Any]:
        parsed = self._extract_json(content)
        return parsed if isinstance(parsed, dict) else {}

    def _extract_json(self, content: str) -> Any | None:
        stripped = content.strip()
        if not stripped:
            return None
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None

    def _fallback_content(self, tool_calls: list[AgentRuntimeToolCall], errors: list[str]) -> str:
        if errors:
            return errors[0]
        if not tool_calls:
            return "Agent run completed."
        names = ", ".join(call.name for call in tool_calls)
        return f"Agent executed tools: {names}"
