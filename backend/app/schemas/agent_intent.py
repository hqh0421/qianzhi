"""Public, versioned evidence for a routing decision (not authorization)."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema

IntentExecutionMode = Literal["specialist", "supervisor"]
IntentTarget = Literal["research", "knowledge", "rpa", "file", "data"]
IntentConstraintSignal = Literal[
    "explicit_no_network", "explicit_no_tools", "explicit_restriction"
]


class AgentIntentDecision(BaseSchema):
    """Observed first/final route. Constraint signals are recognition only.

    The numeric confidence is a legacy heuristic, NOT a calibrated model
    probability or a guarantee that the user restriction was obeyed.
    needs_review is route-level supervisor oversight, not human approval.
    """

    schema_version: Literal["qianzhi.intent.v1"] = "qianzhi.intent.v1"
    initial_execution_mode: IntentExecutionMode
    execution_mode: IntentExecutionMode
    target_agent: IntentTarget | None = None
    reason: str
    fast_path: bool
    needs_review: bool
    confidence: float = Field(ge=0, le=1)
    confidence_kind: Literal["heuristic"] = "heuristic"
    escalated_from: IntentTarget | None = None
    escalation_reason: str | None = None
    constraint_signals: list[IntentConstraintSignal] = Field(default_factory=list)
