"""Step budgeting for the workspace super-agent."""

from __future__ import annotations

import re

DEFAULT_WORKSPACE_AGENT_STEPS = 5
MAX_WORKSPACE_AGENT_STEPS = 20

_SEARCH_INTENT = (
    "\u641c\u7d22",
    "\u8054\u7f51",
    "\u4e0a\u7f51",
    "\u7f51\u4e0a",
    "\u67e5\u4e00\u4e0b",
    "\u67e5\u4e00\u67e5",
    "\u67e5\u8be2",
    "\u65b0\u95fb",
    "\u6700\u65b0",
    "\u4eca\u5929",
    "\u5f53\u524d",
    "\u73b0\u5728",
    "\u5b9e\u65f6",
    "\u80a1\u4ef7",
    "\u884c\u60c5",
)

_COMPLEX_INTENT = (
    "\u5206\u6790",
    "\u5bf9\u6bd4",
    "\u603b\u7ed3",
    "\u65b9\u6848",
    "\u89c4\u5212",
    "\u751f\u6210",
    "\u521b\u5efa",
    "\u642d\u5efa",
    "\u8bbe\u8ba1",
    "\u6392\u67e5",
    "\u4fee\u590d",
    "\u4f18\u5316",
    "\u5de5\u4f5c\u6d41",
    "\u77e5\u8bc6\u5e93",
)

_SIMPLE_INTENT = (
    "\u4f60\u597d",
    "hello",
    "hi",
    "\u8c22\u8c22",
    "\u5f53\u524d\u65f6\u95f4",
    "\u4eca\u5929\u51e0\u53f7",
)


def resolve_workspace_agent_max_steps(prompt: str, requested_max_steps: int) -> int:
    """Choose a conservative model-loop budget from task intent.

    The public API still accepts maxSteps. When the caller sends a value above
    the default, treat it as an explicit override. Otherwise choose a budget that
    leaves room for tool use plus a final synthesis pass.
    """

    if requested_max_steps > DEFAULT_WORKSPACE_AGENT_STEPS:
        return min(requested_max_steps, MAX_WORKSPACE_AGENT_STEPS)

    text = (prompt or "").strip().lower()
    if not text:
        return DEFAULT_WORKSPACE_AGENT_STEPS

    budget = DEFAULT_WORKSPACE_AGENT_STEPS

    if any(keyword in text for keyword in _SEARCH_INTENT):
        budget = max(budget, 10)

    if any(keyword in text for keyword in _COMPLEX_INTENT):
        budget = max(budget, 12)

    if len(text) > 120 or len(re.findall(r"[\uff0c,\uff1b;\u3002.\n]", text)) >= 3:
        budget = max(budget, 12)

    if any(keyword in text for keyword in _SIMPLE_INTENT) and len(text) <= 20:
        budget = min(budget, DEFAULT_WORKSPACE_AGENT_STEPS)

    return min(budget, MAX_WORKSPACE_AGENT_STEPS)
