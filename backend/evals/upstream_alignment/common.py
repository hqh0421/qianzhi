"""Shared deterministic stimuli and observations; no agent execution here."""

import json
from pathlib import Path


def cases():
    return json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))


def next_response(case, messages):
    """Both adapters use the same message-driven model, including call IDs."""
    tool_messages = [message for message in messages if message["role"] == "tool"]
    if case["kind"] == "files":
        calls = [
            {"id": "file-write", "name": "write_file", "arguments": {
                "file_path": "/alignment.txt", "content": "alignment-content",
            }},
            {"id": "file-read", "name": "read_file", "arguments": {"file_path": "/alignment.txt"}},
        ]
        if len(tool_messages) < 2:
            return "", [calls[len(tool_messages)]]
        content = str(tool_messages[-1]["content"])
        return "file:alignment-content" if "alignment-content" in content else "file:missing", []
    if tool_messages:
        values = []
        for message in tool_messages:
            content = message["content"]
            try:
                content = json.loads(content)["summary"]
            except (ValueError, TypeError, KeyError):
                pass
            values.append(str(content))
        return "done:" + ",".join(sorted(values)), []
    if case.get("values"):
        return "", [
            {"id": f"call-{index}", "name": "custom_action", "arguments": {"value": value}}
            for index, value in enumerate(case["values"])
        ]
    marker = any(message.get("content") == "alignment-context" for message in messages)
    return "governed" if marker else "done", []


def pairs_valid(observed):
    for messages in observed:
        pending = set()
        for message in messages:
            for call in message.get("tool_calls", []):
                pending.add(call["id"])
            if message["role"] == "tool":
                call_id = message.get("tool_call_id")
                if call_id not in pending:
                    return False
                pending.remove(call_id)
        if pending:
            return False
    return True


def observation(answer, observed, executions):
    return {
        "answer": answer, "model_calls": len(observed),
        # Execution order is intentionally unspecified for independent parallel calls.
        "executions": sorted(executions), "tool_pairs_valid": pairs_valid(observed),
    }
