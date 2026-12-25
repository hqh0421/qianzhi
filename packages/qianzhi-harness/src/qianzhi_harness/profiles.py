"""Model capability tier profiles & tool budget cap middleware (aligned with Qianzhi 19/FR-4)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from qianzhi_harness.engine import LoopRequest, Middleware

__all__ = [
    "ConstraintProfile",
    "ProfileConfig",
    "ToolBudgetCapMiddleware",
    "infer_profile_from_model",
    "resolve_profile",
]

ConstraintProfile = Literal["guarded", "balanced", "autonomous"]

_PRIORITY_TOOLS = frozenset({"write_todos", "load_tool_detail"})


@dataclass(frozen=True)
class ProfileConfig:
    """Declarative runtime scaffolding knobs for a model capability tier."""

    profile: ConstraintProfile
    soft_tool_errors: bool
    max_visible_tools: int | None
    default_max_repairs: int
    allow_plan_scaffold: bool


_PROFILE_TABLE: dict[ConstraintProfile, ProfileConfig] = {
    "guarded": ProfileConfig(
        profile="guarded",
        soft_tool_errors=True,
        max_visible_tools=5,
        default_max_repairs=3,
        allow_plan_scaffold=True,
    ),
    "balanced": ProfileConfig(
        profile="balanced",
        soft_tool_errors=True,
        max_visible_tools=None,
        default_max_repairs=2,
        allow_plan_scaffold=True,
    ),
    "autonomous": ProfileConfig(
        profile="autonomous",
        soft_tool_errors=False,
        max_visible_tools=None,
        default_max_repairs=1,
        allow_plan_scaffold=False,
    ),
}

_GUARDED_HINTS = ("flash", "mini", "7b", "8b", "14b", "lite")
_AUTONOMOUS_HINTS = ("claude", "gpt-4.1", "gpt-5", "o1", "o3", "deepseek-r1", "qwen-max")


def infer_profile_from_model(model_name: str) -> ConstraintProfile:
    """Infer a sensible default profile from the model name."""
    lowered = str(model_name or "").strip().lower()
    if any(hint in lowered for hint in _GUARDED_HINTS):
        return "guarded"
    if any(hint in lowered for hint in _AUTONOMOUS_HINTS):
        return "autonomous"
    return "balanced"


def resolve_profile(raw: str | None, default: ConstraintProfile = "balanced") -> ProfileConfig:
    """Normalize a profile name and return its ProfileConfig (unknown values fall back safely)."""
    value = str(raw or "").strip().lower()
    if value in _PROFILE_TABLE:
        return _PROFILE_TABLE[value]  # type: ignore[index]
    return _PROFILE_TABLE[default]


class ToolBudgetCapMiddleware(Middleware):
    """Keep visible tools capped for weaker models while preserving contract/loader tools."""

    name = "tool_budget_cap"
    harness_layer = "structure"

    def __init__(self, *, max_visible_tools: int = 5) -> None:
        if max_visible_tools < 1:
            raise ValueError("max_visible_tools must be >= 1")
        self.max_visible_tools = int(max_visible_tools)

    async def awrap_model_call(
        self,
        request: LoopRequest,
        handler: Callable[[LoopRequest], Awaitable[Any]],
    ) -> Any:
        tools = list(request.tools)
        if len(tools) <= self.max_visible_tools:
            return await handler(request)

        priority = [t for t in tools if getattr(t, "name", "") in _PRIORITY_TOOLS]
        others = [t for t in tools if getattr(t, "name", "") not in _PRIORITY_TOOLS]
        kept = (priority + others)[: self.max_visible_tools]
        return await handler(request.override(tools=kept))
