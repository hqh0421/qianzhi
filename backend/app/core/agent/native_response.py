"""Compatibility projection from Native LangGraph state to the public runtime response."""

from __future__ import annotations

import json
from typing import Any

from app.core.agent.langgraph_runtime import GraphRunResult
from app.schemas.agent_runtime import AgentRuntimeRunResponse, AgentRuntimeToolCall


def _text_content(value: Any) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        return str(value or "")
    parts = []
    for block in value:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") in {"text", "output_text"}:
            parts.append(str(block.get("text") or ""))
    return "".join(parts)


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        return {}
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {"ok": True, "summary": value}
    return parsed if isinstance(parsed, dict) else {"ok": True, "data": parsed}


def map_native_run_response(result: GraphRunResult, *, model: str) -> AgentRuntimeRunResponse:
    """Map Native graph output without exposing checkpoint state or host secrets."""
    messages = list(result.state.get("messages") or [])
    call_arguments: dict[str, tuple[str, dict[str, Any]]] = {}
    tool_calls: list[AgentRuntimeToolCall] = []
    errors: list[str] = []
    tokens = {"prompt": 0, "completion": 0, "total": 0}
    content = ""

    for message in messages:
        usage = getattr(message, "usage_metadata", None) or {}
        tokens["prompt"] += int(usage.get("input_tokens") or 0)
        tokens["completion"] += int(usage.get("output_tokens") or 0)
        tokens["total"] += int(
            usage.get("total_tokens") or (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0)
        )
        for call in list(getattr(message, "tool_calls", None) or []):
            call_id = str(call.get("id") or "")
            call_arguments[call_id] = (str(call.get("name") or ""), dict(call.get("args") or {}))
        if getattr(message, "type", "") == "ai" and _text_content(getattr(message, "content", "")):
            content = _text_content(message.content)
        if getattr(message, "type", "") != "tool":
            continue
        call_id = str(getattr(message, "tool_call_id", "") or "")
        fallback_name, arguments = call_arguments.get(call_id, ("", {}))
        name = str(getattr(message, "name", "") or fallback_name)
        payload = _json_object(getattr(message, "content", ""))
        tool_calls.append(AgentRuntimeToolCall(name=name, arguments=arguments, result=payload))
        if payload.get("ok") is False:
            reported = payload.get("errors")
            if isinstance(reported, list):
                errors.extend(str(item) for item in reported)
            elif payload.get("summary"):
                errors.append(str(payload["summary"]))

    approval_id = f"native:{result.thread_id}" if result.thread_id else ""
    interrupt_payloads = []
    for item in result.interrupts:
        value = item.value if isinstance(getattr(item, "value", None), dict) else {}
        if value.get("kind") != "qianzhi_tool_approval":
            continue
        base = {
            "approvalKey": str(value.get("approval_key") or ""),
            "interruptId": str(item.id),
        }
        nested = value.get("nested_approvals")
        if isinstance(nested, list) and nested:
            interrupt_payloads.extend(
                {
                    **base,
                    "tool": str(child.get("tool") or ""),
                    "arguments": dict(child.get("arguments") or {}),
                    "subagent": str(value.get("tool") or ""),
                }
                for child in nested
                if isinstance(child, dict)
            )
        else:
            interrupt_payloads.append(
                {
                    **base,
                    "tool": str(value.get("tool") or ""),
                    "arguments": dict(value.get("arguments") or {}),
                }
            )
    approval_keys = list(dict.fromkeys(item["approvalKey"] for item in interrupt_payloads))
    approval_requests = [
        {**item, "approvalId": approval_id, "approvalKeys": approval_keys} for item in interrupt_payloads
    ]
    structured = {
        "native": True,
        "nativeRunId": result.run_id,
        "nativeThreadId": result.thread_id,
        "nativeInterruptIds": [item["interruptId"] for item in interrupt_payloads],
        "approvalId": approval_id or None,
        "approvalRequests": approval_requests,
    }
    if result.status == "waiting_approval" and not content:
        content = "操作已暂停，等待你批准后继续执行。"

    # Reuse the existing public citation contract; this function only consumes
    # normalized tool-call results and does not expose graph/checkpoint state.
    from app.core.agent.runtime import _collect_citations_from_tool_calls

    return AgentRuntimeRunResponse(
        content=content,
        status=result.status,
        model=model,
        tokens=tokens,
        toolCalls=tool_calls,
        citations=_collect_citations_from_tool_calls(tool_calls),
        structured=structured,
        errors=errors,
    )
