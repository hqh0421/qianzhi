"""场景包运行器：执行 demo 与评测。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.core.agent.framework import AgentExecutionContext
from app.core.agent.harness.create_agent import HarnessAgent, create_agent
from app.core.agent.harness.scenarios.loader import ScenarioPackage
from app.libs.logging import get_logger

logger = get_logger("agent.harness.scenarios.runner")


@dataclass
class DemoResult:
    ok: bool
    step_results: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    ok: bool
    results: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class ScenarioRunner:
    """运行场景包的 demo.yaml 和 evals/*.yaml。"""

    def __init__(
        self,
        harness_factory: Callable[..., HarnessAgent] = create_agent,
    ) -> None:
        self.harness_factory = harness_factory

    def _build_agent(self, package: ScenarioPackage) -> HarnessAgent:
        return self.harness_factory(
            model=package.model,
            system_prompt=package.system_prompt,
            backend=package.backend,
            subagents=package.subagents,
            skills=package.skills,
            memory=package.memory,
            permissions=package.permissions,
            auto_reset_backend=False,
            max_steps=package.max_steps,
            execution_mode=package.execution_mode,
            name=package.id,
        )

    async def run_demo(
        self, package: ScenarioPackage, demo_name: str | None = None,
        *, context: AgentExecutionContext | None = None,
    ) -> DemoResult:
        demo = package.demo
        if not demo:
            return DemoResult(ok=False, errors=["场景包缺少 demo.yaml"])

        agent = self._build_agent(package)
        step_results: list[dict[str, Any]] = []
        errors: list[str] = []
        messages: list[dict[str, Any]] = []

        setup = demo.get("setup") or []
        if "reset_backend" in setup and package.backend:
            package.backend.reset()

        steps = demo.get("steps") or []
        for step in steps:
            user_text = step.get("user", "")
            messages.append({"role": "user", "content": user_text})
            try:
                response = await agent.run(messages, **({"context": context} if context else {}))
            except Exception as exc:
                errors.append(f"步骤 {step.get('id')}: {exc}")
                step_results.append({"id": step.get("id"), "ok": False, "errors": [str(exc)], "tool_calls": []})
                break
            status = getattr(response, "status", "succeeded")
            if status not in {"succeeded", "completed"}:
                error = f"步骤 {step.get('id')}: runtime status={status}; 需要宿主处理审批/恢复或失败"
                errors.append(error)
                step_results.append({"id": step.get("id"), "ok": False, "errors": [error], "tool_calls": []})
                break
            assistant_content = getattr(response, "content", "")
            messages.append({"role": "assistant", "content": assistant_content})

            tool_calls = getattr(response, "tool_calls", []) or []
            called_names = {tc.name for tc in tool_calls}

            expect = step.get("expect") or []
            step_ok, step_errors = self._check_expect(
                expect, assistant_content, called_names, tool_calls
            )
            step_results.append({
                "id": step.get("id"),
                "ok": step_ok,
                "errors": step_errors,
                "tool_calls": list(called_names),
            })
            if not step_ok:
                errors.extend(step_errors)

        asserts = demo.get("assert") or []
        assert_ok, assert_errors = self._check_asserts(asserts, step_results)
        if not assert_ok:
            errors.extend(assert_errors)

        return DemoResult(ok=len(errors) == 0, step_results=step_results, errors=errors)

    async def run_eval(self, package: ScenarioPackage) -> EvalReport:
        # V1 阶段把 eval 视为无用户输入的 demo 断言集合
        demo_result = await self.run_demo(package)
        results: list[dict[str, Any]] = []
        for item in package.evals:
            results.append({
                "name": item.get("name", "unnamed"),
                "ok": demo_result.ok,
                "errors": demo_result.errors,
            })
        return EvalReport(ok=demo_result.ok, results=results, errors=demo_result.errors)

    def _check_expect(
        self,
        expect: list[dict[str, Any]],
        response_text: str,
        called_names: set[str],
        tool_calls: list[Any],
    ) -> tuple[bool, list[str]]:
        errors: list[str] = []
        for rule in expect:
            if "tool_called" in rule:
                tool = rule["tool_called"]
                if tool not in called_names:
                    errors.append(f"期望调用工具 {tool}，实际未调用")
            if "response_contains" in rule:
                text = rule["response_contains"]
                if text not in response_text:
                    errors.append(f"期望回复包含“{text}”，实际没有")
        return len(errors) == 0, errors

    def _check_asserts(
        self,
        asserts: list[dict[str, Any]],
        step_results: list[dict[str, Any]],
    ) -> tuple[bool, list[str]]:
        errors: list[str] = []
        for rule in asserts:
            atype = rule.get("type")
            if atype == "tool_called":
                tool = rule.get("tool")
                all_called = {name for step in step_results for name in step.get("tool_calls", [])}
                if tool not in all_called:
                    errors.append(f"断言失败：未调用工具 {tool}")
        return len(errors) == 0, errors
