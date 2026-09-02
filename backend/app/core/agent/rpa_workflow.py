"""Compile successful browser trajectories into deterministic workflow drafts."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any
from urllib.parse import urlparse

_PARAMETERIZED_FIELDS = ("value", "file_ref", "fileRef")


def compile_rpa_workflow(*, objective: str, url: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    compiled_steps: list[dict[str, Any]] = []
    input_properties: dict[str, dict[str, Any]] = {}
    required: list[str] = []
    for index, source in enumerate(steps):
        step = deepcopy(source)
        for field in _PARAMETERIZED_FIELDS:
            if field not in step or step[field] in {None, ""}:
                continue
            canonical = "fileRef" if field in {"file_ref", "fileRef"} else "value"
            input_name = f"step_{index + 1}_{canonical}"
            step.pop(field, None)
            step[canonical] = f"%{input_name}%"
            input_properties[input_name] = {"type": "string", "sensitive": canonical == "fileRef"}
            required.append(input_name)
        compiled_steps.append(step)

    fingerprint_payload = json.dumps(
        {"origin": origin, "steps": compiled_steps},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    workflow_id = "rpa_" + hashlib.sha256(fingerprint_payload.encode("utf-8")).hexdigest()[:20]
    return {
        "schemaVersion": "rpa-workflow/v1",
        "workflowId": workflow_id,
        "revision": 1,
        "objective": objective,
        "origin": origin,
        "inputSchema": {
            "type": "object",
            "properties": input_properties,
            "required": required,
            "additionalProperties": False,
        },
        "steps": compiled_steps,
        "executionMode": "deterministic_replay",
        "status": "draft",
    }


def replay_rpa_workflow(
    definition: dict[str, Any],
    *,
    url: str,
    inputs: dict[str, Any],
) -> list[dict[str, Any]]:
    if definition.get("schemaVersion") != "rpa-workflow/v1":
        raise ValueError("unsupported_rpa_workflow_version")
    origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    if definition.get("origin") != origin:
        raise ValueError("rpa_workflow_origin_mismatch")
    schema = definition.get("inputSchema") or {}
    required = set(schema.get("required") or [])
    missing = sorted(required - set(inputs))
    if missing:
        raise ValueError(f"rpa_workflow_missing_inputs:{','.join(missing)}")

    steps = deepcopy(list(definition.get("steps") or []))
    for step in steps:
        for field, value in list(step.items()):
            if not isinstance(value, str) or not (value.startswith("%") and value.endswith("%")):
                continue
            name = value[1:-1]
            if name not in inputs:
                raise ValueError(f"rpa_workflow_missing_input:{name}")
            step[field] = inputs[name]
    return steps
