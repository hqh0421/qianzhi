"""Workflow trace construction and persistence helpers.

首版目标：
1. 生成稳定的 workflow trace schema，供运行日志 / 审计面板消费
2. 与 workflow_service 解耦，避免执行逻辑和 trace 渲染逻辑堆在一起
3. 支持老 run 在 trace 未落库时做兼容回放
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any


def coerce_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def trace_status(status: str) -> str:
    return "error" if status in {"failed", "error", "skipped"} else "success"


def trace_iso_offset(started_at: str, offset_ms: int) -> str:
    if not started_at:
        return ""
    try:
        dt = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        return (dt + timedelta(milliseconds=max(0, offset_ms))).isoformat().replace("+00:00", "Z")
    except Exception:
        return started_at


def build_nested_tool_trace_children(data: object, started_at: str, node_duration_ms: int, prefix: str) -> list[dict]:
    if not isinstance(data, dict):
        return []
    nested_calls = data.get("toolCalls")
    if not isinstance(nested_calls, list) or not nested_calls:
        return []

    child_spans: list[dict] = []
    call_count = max(1, len(nested_calls))
    per_tool_ms = max(1, node_duration_ms // call_count)
    for index, call in enumerate(nested_calls):
        if not isinstance(call, dict):
            continue
        result = call.get("result") if isinstance(call.get("result"), dict) else {}
        offset_ms = per_tool_ms * index
        child_spans.append({
            "id": f"{prefix}-nested-{index}",
            "name": call.get("name") or f"nested_tool_{index + 1}",
            "type": "tool",
            "status": "error" if result.get("ok") is False else "success",
            "duration": per_tool_ms,
            "startTime": trace_iso_offset(started_at, offset_ms),
            "endTime": trace_iso_offset(started_at, min(node_duration_ms, offset_ms + per_tool_ms)),
            "input": call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
            "output": result,
            "errorMessage": "; ".join(result.get("errors", [])) if isinstance(result.get("errors"), list) and result.get("errors") else None,
        })
    return child_spans


def build_agent_child_spans(step: dict, started_at: str, node_duration_ms: int) -> list[dict]:
    outputs = step.get("outputs") if isinstance(step.get("outputs"), dict) else {}
    tool_calls = outputs.get("toolCalls") if isinstance(outputs, dict) else None
    if not isinstance(tool_calls, list) or not tool_calls:
        return []

    child_spans: list[dict] = []
    model_span_id = f"{step.get('nodeId', 'node')}-model"
    step_tokens = {
        "input": coerce_int(outputs.get("inputTokens")),
        "output": coerce_int(outputs.get("outputTokens")),
        "total": coerce_int(step.get("tokens")),
    }
    child_spans.append({
        "id": model_span_id,
        "name": f"{step.get('title') or step.get('nodeId')} model",
        "type": "model",
        "status": trace_status(step.get("status", "succeeded")),
        "duration": max(0, node_duration_ms),
        "startTime": started_at,
        "endTime": trace_iso_offset(started_at, node_duration_ms),
        "model": outputs.get("model") or step.get("model") or "agent-model",
        "provider": "agent-runtime",
        "finishReason": "tool_calls",
        "tokens": step_tokens,
        "input": step.get("inputs") if isinstance(step.get("inputs"), dict) else {},
        "output": {"structured": outputs.get("structured"), "errors": outputs.get("errors")},
        "modelToolCalls": [
            {
                "id": f"{step.get('nodeId', 'node')}-tool-{index}",
                "name": call.get("name", ""),
                "arguments": call.get("arguments", {}),
            }
            for index, call in enumerate(tool_calls)
            if isinstance(call, dict)
        ],
    })

    call_count = max(1, len(tool_calls))
    per_tool_ms = max(1, node_duration_ms // call_count)
    for index, call in enumerate(tool_calls):
        if not isinstance(call, dict):
            continue
        offset_ms = per_tool_ms * index
        result = call.get("result") if isinstance(call.get("result"), dict) else {}
        child_spans.append({
            "id": f"{step.get('nodeId', 'node')}-tool-{index}",
            "name": call.get("name") or f"tool_{index + 1}",
            "type": "tool",
            "status": "error" if result.get("ok") is False else "success",
            "duration": per_tool_ms,
            "startTime": trace_iso_offset(started_at, offset_ms),
            "endTime": trace_iso_offset(started_at, min(node_duration_ms, offset_ms + per_tool_ms)),
            "toolCallId": f"{step.get('nodeId', 'node')}-tool-{index}",
            "input": call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
            "output": result,
            "errorMessage": "; ".join(result.get("errors", [])) if isinstance(result.get("errors"), list) and result.get("errors") else None,
            "children": build_nested_tool_trace_children(result.get("data"), started_at, per_tool_ms, f"{step.get('nodeId', 'node')}-tool-{index}"),
        })
    return child_spans


def build_run_trace_payload(
    steps: list[dict],
    run_input: str,
    run_output: str,
    run_status: str,
    duration_ms: int,
    model: str,
    tokens: int,
) -> dict:
    trace_spans: list[dict] = []
    offset_ms = 0

    for index, step in enumerate(steps):
        step_duration_ms = coerce_int(step.get("durationMs"))
        started_at = step.get("startedAt") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + offset_ms / 1000))
        span = {
            "id": step.get("nodeId", f"step_{index + 1}"),
            "name": step.get("title") or step.get("nodeId") or f"Step {index + 1}",
            "type": step.get("type") or "block",
            "status": trace_status(step.get("status", "succeeded")),
            "duration": step_duration_ms,
            "startTime": started_at,
            "endTime": trace_iso_offset(started_at, step_duration_ms),
            "blockId": step.get("nodeId"),
            "executionOrder": index,
            "input": step.get("inputs") if isinstance(step.get("inputs"), dict) else {},
            "output": step.get("outputs") if isinstance(step.get("outputs"), dict) else {"output": step.get("output", "")},
            "tokens": {
                "input": coerce_int(step.get("inputTokens")),
                "output": coerce_int(step.get("outputTokens")),
                "total": coerce_int(step.get("tokens")),
            },
            "errorMessage": step.get("error") or None,
            "children": build_agent_child_spans(step, started_at, step_duration_ms),
        }
        trace_spans.append(span)
        offset_ms += step_duration_ms

    total_span_count = 0

    def _count_spans(spans: list[dict]) -> int:
        total = 0
        for span in spans:
            total += 1 + _count_spans(span.get("children") or [])
        return total

    total_span_count = _count_spans(trace_spans)

    return {
        "traceSpans": [{
            "id": "workflow-execution",
            "name": "Workflow Execution",
            "type": "workflow",
            "status": trace_status(run_status),
            "duration": coerce_int(duration_ms),
            "startTime": steps[0].get("startedAt", "") if steps else "",
            "endTime": trace_iso_offset(steps[0].get("startedAt", "") if steps else "", coerce_int(duration_ms)) if steps else "",
            "model": model,
            "tokens": {"total": coerce_int(tokens)},
            "input": {"input": run_input},
            "output": {"output": run_output},
            "children": trace_spans,
        }] if trace_spans else [],
        "traceSummary": {
            "spanCount": 1 + total_span_count if trace_spans else 0,
            "hasErrors": any(span.get("status") == "error" for span in trace_spans),
        },
    }


def ensure_run_trace_payload(run: dict) -> dict:
    if isinstance(run.get("traceSpans"), list) and isinstance(run.get("traceSummary"), dict):
        return run
    run.update(
        build_run_trace_payload(
            run.get("steps") or [],
            str(run.get("input") or ""),
            str(run.get("output") or ""),
            str(run.get("status") or "succeeded"),
            coerce_int(run.get("durationMs")),
            str(run.get("model") or ""),
            coerce_int(run.get("tokens")),
        )
    )
    return run
