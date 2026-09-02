"""Bounded, deterministic recovery policy for browser task failures."""

from __future__ import annotations

from typing import Any

_HEALING_COMMANDS: dict[str, list[dict[str, Any]]] = {
    "stale_ref": [{"action": "snapshot"}],
    "element_not_found": [{"action": "snapshot"}],
    "page_not_ready": [{"action": "wait_load", "state": "networkidle"}, {"action": "snapshot"}],
    "unexpected_popup": [{"action": "press", "key": "Escape"}, {"action": "snapshot"}],
}


def healing_commands(failure_code: str, *, attempt: int, has_write_actions: bool) -> list[dict[str, Any]]:
    """Return one bounded recovery sequence; never replay side-effecting actions."""
    if has_write_actions or attempt > 1:
        return []
    return [dict(command) for command in _HEALING_COMMANDS.get(failure_code, [])]
