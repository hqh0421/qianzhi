"""RSI 盲评真实 PostgreSQL 冒烟（一次性脚本，不入库）。

验证的不是规则（单测已覆盖），而是**规则在真实库里跑得通**：
迁移出来的表、外键、JSONB、覆盖式写入、审计行是否都按预期落盘。

用法：
  DATABASE_URL=postgresql+asyncpg://postgres:smoke@localhost:15432/qianzhi_smoke \
    backend/.venv/Scripts/python.exe backend/scripts/smoke_rsi_judge_pg.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select, text  # noqa: E402

from app.core.agent.rsi.experiment import CaseSpec  # noqa: E402
from app.db.session_factory import configure, session_factory  # noqa: E402
from app.models.harness_experiment import HarnessExperiment  # noqa: E402
from app.models.harness_judgement import HarnessExperimentVerdict, HarnessJudgement  # noqa: E402
from app.models.identity import AuditLog  # noqa: E402
from app.services import harness_experiment_service, harness_judge_service  # noqa: E402
from app.services.harness_judge_service import JudgeReport  # noqa: E402

BASELINE_TEXT = "基线执行：先读取配置文件，再串行执行三步，最后汇总结果并给出结论。"
CANDIDATE_TEXT = "候选执行：先读取配置文件，再并行执行三步，最后汇总结果并给出结论与风险提示。"

WS = "ws_smoke_rsi"
USER = "u_smoke_rsi"


async def _prefer_candidate(messages) -> tuple[str, int]:
    payload = json.loads(messages[1]["content"])
    candidate_in_a = "并行" in payload["A"]["output"]
    return (
        json.dumps(
            {
                "winner": "A" if candidate_in_a else "B",
                "confidence": 0.9,
                "evidence": [{"quote": "并行执行三步，最后汇总结果"}],
                "reason": "更贴合任务目标",
            }
        ),
        40,
    )


async def main() -> int:
    configure()
    session = session_factory.create_session()
    failures: list[str] = []
    try:
        await _seed(session)
        experiment, plan = await harness_experiment_service.create_experiment(
            session,
            workspace_id=WS,
            subagent_id="research",
            cases=[
                CaseSpec(case_id="case-normal", split="train", user_message="规划三步部署"),
                CaseSpec(
                    case_id="case-critical",
                    split="train",
                    user_message="规划一次回滚",
                    risk_level="high",
                ),
            ],
            baseline_spec={"instructions": "基线提示词正文"},
            candidates=[{"candidateId": "cand-a", "specOverride": {"instructions": "候选提示词正文"}}],
            budget_tokens=100_000,
            actor_id=USER,
        )
        print(f"[1] 实验已建：{experiment.id}，run 数={plan.total_runs}")

        await _complete_runs(session, experiment.id)
        print("[2] run 已回写为 succeeded")

        model = _fake_model()
        used_before = await _used_tokens(session, experiment.id)
        report: JudgeReport = await harness_judge_service.judge_experiment(
            session,
            workspace_id=WS,
            experiment_id=experiment.id,
            judge_model=model,
            judge_caller=_prefer_candidate,
            actor_id=USER,
        )
        print(
            f"[3] 判定完成：对={report.judged_pairs} 结论={report.recommendation} "
            f"token={report.judge_tokens}"
        )
        _check(report.recommendation == "better", f"整体建议应为 better，实际 {report.recommendation}", failures)
        _check(report.judged_pairs == 2, f"应有 2 对判定，实际 {report.judged_pairs}", failures)
        _check(len(report.verdicts) == 1, "应有 1 个候选结论", failures)
        _check(report.verdicts[0].outcome == "better", "候选应判更优", failures)
        _check(report.gates[0].eligible is True, "门禁应放行", failures)

        rows = (
            await session.execute(
                select(HarnessJudgement).where(HarnessJudgement.experiment_id == experiment.id)
            )
        ).scalars().all()
        _check(len(rows) == 2, f"judgements 应落 2 行，实际 {len(rows)}", failures)
        _check(all(row.evidence_for for row in rows), "每行应有已校验证据", failures)

        verdicts = (
            await session.execute(
                select(HarnessExperimentVerdict).where(
                    HarnessExperimentVerdict.experiment_id == experiment.id
                )
            )
        ).scalars().all()
        _check(len(verdicts) == 1, "verdicts 应落 1 行", failures)
        _check(verdicts[0].gate_eligible is True, "verdict 行 gate_eligible 应为 true", failures)

        audit = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.resource_id == experiment.id, AuditLog.action == "harness_rsi.judge"
                )
            )
        ).scalars().all()
        _check(len(audit) == 1, f"应有 1 条 judge 审计，实际 {len(audit)}", failures)

        # 重跑：必须覆盖而不是追加
        await harness_judge_service.judge_experiment(
            session,
            workspace_id=WS,
            experiment_id=experiment.id,
            judge_model=model,
            judge_caller=_prefer_candidate,
            actor_id=USER,
        )
        rows_again = (
            await session.execute(
                select(HarnessJudgement).where(HarnessJudgement.experiment_id == experiment.id)
            )
        ).scalars().all()
        _check(len(rows_again) == 2, f"重跑后仍应 2 行，实际 {len(rows_again)}", failures)

        refreshed = (
            await session.execute(
                select(HarnessExperiment).where(HarnessExperiment.id == experiment.id)
            )
        ).scalars().first()
        expected = used_before + report.judge_tokens * 2
        _check(
            refreshed.used_tokens == expected,
            f"预算应累计两次判定 token（期望 {expected}，实际 {refreshed.used_tokens}）",
            failures,
        )
        print(f"[4] 幂等与成本归集通过（used_tokens {used_before} → {refreshed.used_tokens}）")

        # 劣化候选必须被门禁挡住：换成"基线更好"的 judge
        await harness_judge_service.judge_experiment(
            session,
            workspace_id=WS,
            experiment_id=experiment.id,
            judge_model=model,
            judge_caller=_prefer_baseline,
            actor_id=USER,
        )
        worse = (
            await session.execute(
                select(HarnessExperimentVerdict).where(
                    HarnessExperimentVerdict.experiment_id == experiment.id
                )
            )
        ).scalars().first()
        _check(worse.judge_outcome == "worse", "劣化候选应判更劣", failures)
        _check(worse.gate_eligible is False, "劣化候选不得放行", failures)
        _check("judge_regressed" in (worse.blockers or []), "应记录 judge_regressed", failures)
        print(f"[5] 劣化候选被挡：blockers={worse.blockers}")

        # 劣化候选不得被采纳
        from app.core.agent.rsi.release import ReleaseRejectedError
        from app.services import harness_release_service

        try:
            await harness_release_service.adopt_candidate(
                session,
                workspace_id=WS,
                experiment_id=experiment.id,
                candidate_id="cand-a",
                actor_id=USER,
            )
            failures.append("劣化候选竟然被采纳了")
        except ReleaseRejectedError as exc:
            print(f"[6] 劣化候选采纳被拒：{str(exc)[:60]}")

        # 恢复成"更优"再采纳
        await harness_judge_service.judge_experiment(
            session,
            workspace_id=WS,
            experiment_id=experiment.id,
            judge_model=model,
            judge_caller=_prefer_candidate,
            actor_id=USER,
        )
        release = await harness_release_service.adopt_candidate(
            session,
            workspace_id=WS,
            experiment_id=experiment.id,
            candidate_id="cand-a",
            note="冒烟采纳",
            actor_id=USER,
        )
        _check(release.revision == 1, f"首个版本应为 1，实际 {release.revision}", failures)
        _check(release.status == "active", "采纳后应为 active", failures)
        specs = await harness_release_service.active_specs(session, workspace_id=WS)
        _check(
            specs.get("research", {}).get("instructions") == "候选提示词正文",
            f"运行时应读到发布 spec，实际 {specs}",
            failures,
        )
        print(f"[7] 采纳成功：v{release.revision}，active_specs={specs}")

        # 第二个版本 + 回滚
        await harness_release_service.adopt_candidate(
            session,
            workspace_id=WS,
            experiment_id=experiment.id,
            candidate_id="cand-a",
            actor_id=USER,
        )
        older = await harness_release_service.rollback(
            session, workspace_id=WS, subagent_id="research", reason="冒烟回滚", actor_id=USER
        )
        _check(older.revision == 1, f"回滚目标应为 v1，实际 v{older.revision}", failures)
        specs_after = await harness_release_service.active_specs(session, workspace_id=WS)
        _check(bool(specs_after.get("research")), "回滚后运行时仍应有生效版本", failures)
        print("[8] 回滚成功，指针回到 v1")

        # 被回滚的记录必须留痕
        releases = await harness_release_service.list_releases(
            session, workspace_id=WS, subagent_id="research"
        )
        statuses = {item.revision: item.status for item in releases}
        _check(statuses.get(2) == "rolled_back", f"v2 应标记 rolled_back，实际 {statuses}", failures)
        _check(statuses.get(1) == "active", f"v1 应回到 active，实际 {statuses}", failures)

        adopt_audit = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.workspace_id == WS,
                    AuditLog.action.in_(("harness_rsi.adopt", "harness_rsi.rollback")),
                )
            )
        ).scalars().all()
        _check(len(adopt_audit) >= 3, f"采纳/回滚审计应 ≥3 条，实际 {len(adopt_audit)}", failures)
        print(f"[9] 审计留痕 {len(adopt_audit)} 条（含 2 次采纳 1 次回滚）")
    finally:
        await session.rollback()
        await session.close()
        await _cleanup()

    if failures:
        print("\n冒烟失败：")
        for item in failures:
            print(" -", item)
        return 1
    print("\n冒烟全部通过")
    return 0


async def _prefer_baseline(messages) -> tuple[str, int]:
    payload = json.loads(messages[1]["content"])
    candidate_in_a = "并行" in payload["A"]["output"]
    return (
        json.dumps(
            {
                "winner": "B" if candidate_in_a else "A",
                "confidence": 0.9,
                "evidence": [{"quote": "串行执行三步，最后汇总结果"}],
                "reason": "更保守可靠",
            }
        ),
        40,
    )


async def _seed(session) -> None:
    await session.execute(
        text(
            "INSERT INTO workspaces (id, name, slug, created_at, updated_at) "
            "VALUES (:id, :name, :slug, now(), now()) ON CONFLICT (id) DO NOTHING"
        ),
        {"id": WS, "name": "RSI Smoke", "slug": WS},
    )
    await session.execute(
        text(
            "INSERT INTO users (id, email, name, password_hash, is_active, is_superuser, "
            "created_at, updated_at) VALUES (:id, :email, :name, 'x', true, true, now(), now()) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        {"id": USER, "email": "rsi-smoke@example.test", "name": "RSI Smoke"},
    )
    await session.commit()


async def _complete_runs(session, experiment_id: str) -> None:
    from app.core.agent.rsi.experiment import RunOutcome
    from app.models.harness_experiment import HarnessExperimentRun

    for _ in range(20):
        run = await harness_experiment_service.claim_next_run(session, experiment_id)
        if run is None:
            break
        ok = run.variant == "baseline"
        await harness_experiment_service.record_run_result(
            session,
            run.id,
            RunOutcome(
                ok=True,
                input_tokens=50,
                output_tokens=70,
                output_excerpt=BASELINE_TEXT if ok else CANDIDATE_TEXT,
            ),
        )
    remaining = (
        await session.execute(
            select(HarnessExperimentRun).where(
                HarnessExperimentRun.experiment_id == experiment_id,
                HarnessExperimentRun.status.in_(("queued", "running")),
            )
        )
    ).scalars().all()
    if remaining:
        raise RuntimeError(f"仍有 {len(remaining)} 条 run 未落终态")


async def _cleanup() -> None:
    session = session_factory.create_session()
    try:
        await session.execute(
            text("DELETE FROM harness_experiments WHERE workspace_id = :ws"), {"ws": WS}
        )
        await session.execute(text("DELETE FROM workspaces WHERE id = :ws"), {"ws": WS})
        await session.commit()
    finally:
        await session.close()


async def _used_tokens(session, experiment_id: str) -> int:
    row = (
        await session.execute(
            select(HarnessExperiment).where(HarnessExperiment.id == experiment_id)
        )
    ).scalars().first()
    return int(row.used_tokens or 0)


def _fake_model():
    from types import SimpleNamespace

    return SimpleNamespace(id="m-smoke", provider_id="deepseek", model="judge", api_key="sk-x")


def _check(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
