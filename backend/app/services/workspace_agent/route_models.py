"""Routing contracts for the workspace-agent entrypoint."""

from __future__ import annotations

from pydantic import Field

from app.schemas.agent_intent import (
    AgentIntentDecision,
    IntentConstraintSignal,
    IntentExecutionMode,
    IntentTarget,
)
from app.schemas.model import BaseSchema


class WorkspaceAgentRouteDecision(BaseSchema):
    execution_mode: IntentExecutionMode = "supervisor"
    target_agent: IntentTarget | None = None
    needs_review: bool = True
    reason: str = "supervisor_fallback"
    confidence: float = 0.0
    constraint_signals: list[IntentConstraintSignal] = Field(default_factory=list)

    def public_evidence(
        self,
        *,
        execution_mode: IntentExecutionMode,
        needs_review: bool,
        escalation_reason: str | None = None,
    ) -> AgentIntentDecision:
        """Expose only bounded decision fields, never the prompt or trace contents."""
        escalated = self.execution_mode == "specialist" and execution_mode == "supervisor"
        return AgentIntentDecision(
            initial_execution_mode=self.execution_mode,
            execution_mode=execution_mode,
            target_agent=self.target_agent,
            reason=self.reason,
            fast_path=execution_mode == "specialist",
            needs_review=needs_review,
            confidence=self.confidence,
            escalated_from=self.target_agent if escalated else None,
            escalation_reason=escalation_reason if escalated else None,
            constraint_signals=self.constraint_signals,
        )
