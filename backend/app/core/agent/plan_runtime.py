"""Shared state and verification contracts for Plan-and-Execute runtimes."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, Field

PlanStepStatus = Literal["pending", "ready", "running", "verifying", "done", "blocked", "failed", "skipped"]
ObservationOutcome = Literal["passed", "partial", "blocked", "failed"]
PlanStepVerifier = Callable[["PlanStepState", list[dict[str, Any]]], "PlanStepObservation"]


class PlanStepObservation(BaseModel):
    """Domain-neutral evidence returned by a step verifier."""

    outcome: ObservationOutcome
    state_changed: bool = Field(alias="stateChanged")
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    failure_code: str | None = Field(default=None, alias="failureCode")
    retryable: bool = False
    requires_replan: bool = Field(default=False, alias="requiresReplan")

    model_config = {"populate_by_name": True}


class PlanStepState(BaseModel):
    id: str
    description: str
    success_criteria: str = Field(alias="successCriteria")
    owner: str | None = None
    dependencies: list[str] = Field(default_factory=list)
    status: PlanStepStatus = "pending"
    attempts: int = 0
    last_observation: PlanStepObservation | None = Field(default=None, alias="lastObservation")

    model_config = {"populate_by_name": True}


class PlanRuntimeState(BaseModel):
    """Program-owned plan state; models may propose but never mutate it directly."""

    objective: str
    steps: list[PlanStepState]
    success_criteria: list[str] = Field(default_factory=list, alias="successCriteria")
    plan_version: int = Field(default=1, alias="planVersion")
    current_step_index: int = Field(default=0, alias="currentStepIndex")
    replan_count: int = Field(default=0, alias="replanCount")
    recent_fingerprints: list[str] = Field(default_factory=list, alias="recentFingerprints")
    stagnant_observations: int = Field(default=0, alias="stagnantObservations")
    confirmed_facts: list[dict[str, Any]] = Field(default_factory=list, alias="confirmedFacts")
    failed_paths: list[dict[str, Any]] = Field(default_factory=list, alias="failedPaths")
    blockers: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"populate_by_name": True}

    @classmethod
    def from_plan(cls, plan: dict[str, Any]) -> "PlanRuntimeState":
        return cls.model_validate(plan)

    def current_step(self) -> PlanStepState | None:
        if self.current_step_index >= len(self.steps):
            return None
        return self.steps[self.current_step_index]

    def start_current_step(self) -> PlanStepState | None:
        step = self.current_step()
        if step is not None:
            step.status = "running"
            step.attempts += 1
        return step

    def apply_observation(self, observation: PlanStepObservation) -> PlanStepState | None:
        """Apply verifier output and advance only on an explicit pass."""
        step = self.current_step()
        if step is None:
            return None
        step.last_observation = observation
        if observation.state_changed:
            self.stagnant_observations = 0
        else:
            self.stagnant_observations += 1
        if observation.evidence:
            self.confirmed_facts = [*self.confirmed_facts, *observation.evidence][-20:]
        if observation.outcome == "failed":
            self.failed_paths = [
                *self.failed_paths,
                {"stepId": step.id, "failureCode": observation.failure_code},
            ][-10:]
        if observation.outcome == "blocked":
            self.blockers = [
                *self.blockers,
                {"stepId": step.id, "failureCode": observation.failure_code},
            ][-10:]
        if observation.outcome == "passed":
            step.status = "done"
            self.current_step_index += 1
            next_step = self.current_step()
            if next_step is not None:
                next_step.status = "ready"
        elif observation.outcome == "blocked":
            step.status = "blocked"
        elif observation.outcome == "failed" and not observation.retryable:
            step.status = "failed"
        else:
            step.status = "ready"
        return step

    def record_action_fingerprint(self, tool_name: str, arguments: dict[str, Any]) -> str:
        step = self.current_step()
        payload = {
            "stepId": step.id if step else None,
            "tool": tool_name,
            "arguments": arguments,
        }
        digest = hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        self.recent_fingerprints = [*self.recent_fingerprints, digest][-8:]
        return digest

    def is_repeating(self, *, threshold: int = 3) -> bool:
        if len(self.recent_fingerprints) < threshold:
            return False
        return len(set(self.recent_fingerprints[-threshold:])) == 1

    def apply_revised_plan(self, revised_plan: dict[str, Any]) -> None:
        """Replace only unfinished work and retain verified steps as immutable history."""
        revision = PlanRuntimeState.from_plan(revised_plan)
        completed = [step for step in self.steps if step.status in {"done", "skipped"}]
        completed_ids = {step.id for step in completed}
        remaining = [step for step in revision.steps if step.id not in completed_ids]
        self.objective = revision.objective
        self.success_criteria = revision.success_criteria
        self.steps = [*completed, *remaining]
        self.current_step_index = len(completed)
        if self.current_step() is not None:
            self.current_step().status = "ready"
        self.plan_version += 1
        self.replan_count += 1

    @property
    def completed(self) -> bool:
        return bool(self.steps) and all(step.status in {"done", "skipped"} for step in self.steps)


class PlanJudgement(BaseModel):
    passed: bool
    completed_steps: int = Field(alias="completedSteps")
    total_steps: int = Field(alias="totalSteps")
    gaps: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class PlanVerifierRegistry:
    """Maps domain owners to evidence-aware step verifiers."""

    def __init__(self) -> None:
        self._verifiers: dict[str, PlanStepVerifier] = {}

    def register(self, owner: str, verifier: PlanStepVerifier) -> None:
        self._verifiers[owner] = verifier

    def verify(
        self,
        owner: str,
        step: PlanStepState,
        tool_results: list[dict[str, Any]],
    ) -> PlanStepObservation:
        verifier = self._verifiers.get(owner, verify_step_from_tool_results)
        return verifier(step, tool_results)


def create_default_plan_verifier_registry() -> PlanVerifierRegistry:
    registry = PlanVerifierRegistry()
    registry.register("rpa", verify_rpa_step)
    registry.register("workflow", verify_workflow_step)
    return registry


def verify_step_from_tool_results(
    _step: PlanStepState,
    tool_results: list[dict[str, Any]],
) -> PlanStepObservation:
    observations = [observation_from_tool_result(result) for result in tool_results]
    outcomes = {item.outcome for item in observations}
    if "blocked" in outcomes:
        outcome: ObservationOutcome = "blocked"
    elif "failed" in outcomes:
        outcome = "failed"
    elif "partial" in outcomes:
        outcome = "partial"
    else:
        outcome = "passed"
    return PlanStepObservation(
        outcome=outcome,
        stateChanged=any(item.state_changed for item in observations),
        evidence=[evidence for item in observations for evidence in item.evidence][-20:],
        failureCode=next((item.failure_code for item in observations if item.failure_code), None),
        retryable=any(item.retryable for item in observations),
        requiresReplan=any(item.requires_replan for item in observations),
    )


def verify_rpa_step(
    step: PlanStepState,
    tool_results: list[dict[str, Any]],
) -> PlanStepObservation:
    """RPA steps honor browser verification and never promote partial recovery."""
    observation = verify_step_from_tool_results(step, tool_results)
    statuses = {
        (result.get("data") or {}).get("status")
        for result in tool_results
        if isinstance(result.get("data"), dict)
    }
    if statuses & {"partial", "waiting_login"} and observation.outcome == "passed":
        observation.outcome = "partial"
        observation.retryable = True
    return observation


def verify_workflow_step(
    step: PlanStepState,
    tool_results: list[dict[str, Any]],
) -> PlanStepObservation:
    """Workflow steps reject failed DAG validation even when a transport call succeeded."""
    observation = verify_step_from_tool_results(step, tool_results)
    for result in tool_results:
        data = result.get("data") if isinstance(result.get("data"), dict) else {}
        report = data.get("executionReport") if isinstance(data.get("executionReport"), dict) else {}
        dag = report.get("dagValidation") if isinstance(report.get("dagValidation"), dict) else {}
        final_judge = report.get("finalJudge") if isinstance(report.get("finalJudge"), dict) else {}
        if report.get("dagIssues") or (dag.get("checked", True) and dag.get("ok") is False):
            return PlanStepObservation(
                outcome="failed",
                stateChanged=True,
                evidence=[{"type": "dagValidation", "result": dag}],
                failureCode="workflow_dag_validation_failed",
                retryable=True,
                requiresReplan=True,
            )
        if final_judge and final_judge.get("passed") is False:
            return PlanStepObservation(
                outcome="failed",
                stateChanged=True,
                evidence=[{"type": "finalJudge", "result": final_judge}],
                failureCode="workflow_final_judge_failed",
                retryable=True,
                requiresReplan=True,
            )
    return observation


def judge_plan_completion(state: PlanRuntimeState) -> PlanJudgement:
    """Deterministic final gate; a model judge may add evidence checks later."""
    gaps: list[dict[str, Any]] = []
    for step in state.steps:
        verified = step.status == "skipped" or (
            step.status == "done"
            and step.last_observation is not None
            and step.last_observation.outcome == "passed"
        )
        if not verified:
            gaps.append(
                {
                    "stepId": step.id,
                    "status": step.status,
                    "successCriteria": step.success_criteria,
                    "failureCode": step.last_observation.failure_code if step.last_observation else None,
                }
            )
    return PlanJudgement(
        passed=not gaps and bool(state.steps),
        completedSteps=len(state.steps) - len(gaps),
        totalSteps=len(state.steps),
        gaps=gaps,
    )


def render_plan_ledger(state: PlanRuntimeState) -> str:
    """Small durable context injected instead of replaying full old observations."""
    payload = {
        "confirmedFacts": state.confirmed_facts[-10:],
        "failedPaths": state.failed_paths[-6:],
        "blockers": state.blockers[-6:],
        "stagnantObservations": state.stagnant_observations,
    }
    return "## Plan Runtime 状态账本\n" + json.dumps(payload, ensure_ascii=False, default=str)


def compact_plan_execution_messages(
    messages: list[dict[str, Any]],
    *,
    keep_recent: int = 8,
) -> list[dict[str, Any]]:
    """Compact old tool payloads for model input while preserving the durable transcript."""
    if len(messages) <= keep_recent:
        return messages
    cutoff = len(messages) - keep_recent
    compacted: list[dict[str, Any]] = []
    for index, message in enumerate(messages):
        if index >= cutoff or message.get("role") != "tool":
            compacted.append(message)
            continue
        raw_content = message.get("content")
        try:
            payload = json.loads(raw_content) if isinstance(raw_content, str) else dict(raw_content or {})
        except (json.JSONDecodeError, TypeError, ValueError):
            payload = {"summary": str(raw_content or "")[:500]}
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        compact_payload = {
            "ok": payload.get("ok"),
            "summary": str(payload.get("summary") or "")[:500],
            "errors": list(payload.get("errors") or [])[:3],
            "status": data.get("status"),
            "reasonCode": data.get("reasonCode"),
            "failureCode": data.get("failureCode"),
            "compacted": True,
        }
        compacted.append({**message, "content": json.dumps(compact_payload, ensure_ascii=False)})
    return compacted


def observation_from_tool_result(result: dict[str, Any]) -> PlanStepObservation:
    """Compatibility adapter until every domain ships its own verifier."""
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verification = data.get("verification") if isinstance(data.get("verification"), dict) else {}
    if verification:
        passed = bool(verification.get("passed"))
        return PlanStepObservation(
            outcome="passed" if passed else "failed",
            stateChanged=bool(data.get("stateChanged", passed)),
            evidence=list(verification.get("checks") or []),
            failureCode=None if passed else str(data.get("failureCode") or "verification_failed"),
            retryable=bool(data.get("retryable", not passed)),
            requiresReplan=bool(data.get("requiresReplan", False)),
        )
    if data.get("status") in {"partial", "waiting_login"}:
        return PlanStepObservation(
            outcome="blocked" if data.get("status") == "waiting_login" else "partial",
            stateChanged=bool(data.get("stateChanged", False)),
            failureCode=str(data.get("failureCode") or data.get("reasonCode") or "") or None,
            retryable=data.get("status") == "partial",
            requiresReplan=bool(data.get("requiresReplan", False)),
        )
    ok = bool(result.get("ok"))
    return PlanStepObservation(
        outcome="passed" if ok else "failed",
        stateChanged=ok,
        failureCode=None if ok else str(data.get("failureCode") or data.get("reasonCode") or "tool_failed"),
        retryable=bool(data.get("retryable", False)),
        requiresReplan=bool(data.get("requiresReplan", False)),
    )
