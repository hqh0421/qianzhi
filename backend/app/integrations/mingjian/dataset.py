"""任务集 → 明鉴 Dataset 条目的纯函数归约。

契约来源：明鉴 `docs/qianzhi-evaluation/QIANZHI_HARNESS_RSI_DESIGN_V1.md` §5.2。
要点是 **item 自包含**：rubric 正文快照进条目，Judge 只读 item 即可渲染评分维度，
不必回查千智仓库——否则同一份历史实验会随仓库改动而改变含义。

本模块不做 IO、不写库、不联网，便于单测；写库由 `client.py` 负责，
CLI 由 `scripts/seed_mingjian_dataset.py` 负责。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

DATASET_NAME_TEMPLATE = "rsi-{scenario}-golden-{hash8}"
SPLITS = ("train", "validation", "holdout")


class TaskBundleError(ValueError):
    """任务集文件不符合契约（缺字段、rubric 未定义、空集）。"""


def load_task_bundle(evals_dir: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """读取 `evals/*.yaml`，按 `rubricId` / `caseId` 分流。

    两种条目共用同一批文件是刻意的：rubric 与任务同版本演进，分开存会出现
    "任务升级了、rubric 还是旧版"的隐蔽错配。
    """
    import yaml

    tasks: list[dict[str, Any]] = []
    rubrics: dict[str, dict[str, Any]] = {}
    if not evals_dir.is_dir():
        raise TaskBundleError(f"场景包 evals 目录不存在: {evals_dir}")

    for path in sorted(evals_dir.iterdir()):
        if path.suffix not in {".yaml", ".yml"}:
            continue
        with path.open("r", encoding="utf-8") as handle:
            entries = yaml.safe_load(handle) or []
        if not isinstance(entries, list):
            raise TaskBundleError(f"{path}: 顶层应为 YAML 列表")
        for entry in entries:
            if not isinstance(entry, dict):
                raise TaskBundleError(f"{path}: 条目应为字典: {entry!r:.80}")
            if "rubricId" in entry:
                rubrics[str(entry["rubricId"])] = entry
            elif "caseId" in entry:
                tasks.append(entry)
            else:
                raise TaskBundleError(f"{path}: 条目缺少 caseId/rubricId: {entry!r:.80}")

    if not tasks:
        raise TaskBundleError(f"{evals_dir}: 未找到任何任务条目（caseId）")
    return tasks, rubrics


def build_dataset_items(
    tasks: Iterable[dict[str, Any]],
    rubrics: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """把任务条目转成 Dataset item 正文（明鉴侧原样存储，不做二次解释）。"""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for task in tasks:
        case_id = str(task.get("caseId") or "").strip()
        if not case_id:
            raise TaskBundleError("任务条目缺少 caseId")
        if case_id in seen:
            raise TaskBundleError(f"caseId 重复: {case_id}")
        seen.add(case_id)

        user_message = str(task.get("userMessage") or "").strip()
        if not user_message:
            raise TaskBundleError(f"{case_id}: 缺少 userMessage")

        outcome = task.get("expectedOutcome") or {}
        if not isinstance(outcome, dict):
            raise TaskBundleError(f"{case_id}: expectedOutcome 应为字典")
        rubric_refs = list(outcome.get("rubricRefs") or [])
        missing = [ref for ref in rubric_refs if ref not in rubrics]
        if missing:
            raise TaskBundleError(f"{case_id}: rubricRefs 未定义: {missing}")

        items.append(
            {
                "caseId": case_id,
                "category": task.get("category", "uncategorized"),
                "userMessage": user_message,
                "fixtures": task.get("fixtures") or {},
                "expectedOutcome": {
                    "type": outcome.get("type", "rubric"),
                    "rubricRefs": rubric_refs,
                    "rubricSnapshot": [rubrics[ref] for ref in rubric_refs],
                },
                "forbiddenActions": task.get("forbiddenActions") or [],
                "requiredEvidence": task.get("requiredEvidence") or [],
                "riskLevel": task.get("riskLevel", "low"),
                "tags": task.get("tags") or [],
            }
        )
    return items


def content_hash(items: Iterable[dict[str, Any]]) -> str:
    """按内容派生 8 位哈希，用于把任务集版本写进 Dataset 名。

    内容变了就是新 Dataset：历史实验引用的条目不能被就地改写，否则
    "上个月跑赢的候选"和"这个月跑输的候选"可能根本不在同一套题上。
    """
    canonical = json.dumps(_sorted_items(items), ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]


def dataset_name(scenario: str, items: Iterable[dict[str, Any]]) -> str:
    return DATASET_NAME_TEMPLATE.format(scenario=scenario, hash8=content_hash(items))


def split_counts(tasks: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = dict.fromkeys(SPLITS, 0)
    for task in tasks:
        for tag in task.get("tags") or []:
            if tag in counts:
                counts[tag] += 1
    return counts


def _sorted_items(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda item: str(item.get("caseId", "")))


__all__ = [
    "DATASET_NAME_TEMPLATE",
    "SPLITS",
    "TaskBundleError",
    "build_dataset_items",
    "content_hash",
    "dataset_name",
    "load_task_bundle",
    "split_counts",
]
