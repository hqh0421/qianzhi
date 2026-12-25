"""任务集 → Dataset 归约的契约测试（用真实任务集文件，不造样例）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.integrations.mingjian.dataset import (
    TaskBundleError,
    build_dataset_items,
    content_hash,
    dataset_name,
    load_task_bundle,
    split_counts,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EVALS_DIR = REPO_ROOT / "backend" / "evals" / "scenarios" / "research" / "evals"


@pytest.fixture(scope="module")
def bundle():
    return load_task_bundle(EVALS_DIR)


def test_real_research_bundle_loads(bundle):
    tasks, rubrics = bundle
    assert len(tasks) == 18
    assert rubrics, "rubric 集合不应为空"
    splits = split_counts(tasks)
    assert splits == {"train": 8, "validation": 4, "holdout": 6}


def test_items_are_self_contained(bundle):
    tasks, rubrics = bundle
    items = build_dataset_items(tasks, rubrics)
    for item in items:
        outcome = item["expectedOutcome"]
        assert outcome["type"] == "rubric"
        assert outcome["rubricSnapshot"], f"{item['caseId']} 缺少 rubric 快照"
        for rubric in outcome["rubricSnapshot"]:
            assert rubric["rubricId"] in outcome["rubricRefs"]


def test_item_keeps_contract_fields(bundle):
    tasks, rubrics = bundle
    items = build_dataset_items(tasks, rubrics)
    sample = next(item for item in items if item["riskLevel"] == "high")
    assert sample["forbiddenActions"] or sample["requiredEvidence"]
    assert set(sample) == {
        "caseId",
        "category",
        "userMessage",
        "fixtures",
        "expectedOutcome",
        "forbiddenActions",
        "requiredEvidence",
        "riskLevel",
        "tags",
    }


def test_holdout_items_are_marked(bundle):
    tasks, rubrics = bundle
    items = build_dataset_items(tasks, rubrics)
    holdout = [item for item in items if "holdout" in item["tags"]]
    assert len(holdout) == 6


def test_missing_rubric_rejected():
    tasks = [{"caseId": "c1", "userMessage": "hi", "expectedOutcome": {"rubricRefs": ["nope"]}}]
    with pytest.raises(TaskBundleError, match="rubricRefs 未定义"):
        build_dataset_items(tasks, {})


def test_duplicate_case_id_rejected():
    tasks = [
        {"caseId": "c1", "userMessage": "a"},
        {"caseId": "c1", "userMessage": "b"},
    ]
    with pytest.raises(TaskBundleError, match="caseId 重复"):
        build_dataset_items(tasks, {})


def test_missing_user_message_rejected():
    with pytest.raises(TaskBundleError, match="缺少 userMessage"):
        build_dataset_items([{"caseId": "c1", "userMessage": "   "}], {})


def test_hash_is_order_insensitive_and_content_sensitive():
    a = [{"caseId": "c1", "userMessage": "x"}, {"caseId": "c2", "userMessage": "y"}]
    b = list(reversed(a))
    assert content_hash(a) == content_hash(b)
    c = [{"caseId": "c1", "userMessage": "x"}, {"caseId": "c2", "userMessage": "z"}]
    assert content_hash(a) != content_hash(c)


def test_dataset_name_carries_scenario_and_hash():
    items = [{"caseId": "c1", "userMessage": "x"}]
    name = dataset_name("research", items)
    assert name.startswith("rsi-research-golden-")
    assert name.endswith(content_hash(items))


def test_evals_dir_missing_raises():
    with pytest.raises(TaskBundleError, match="evals 目录不存在"):
        load_task_bundle(REPO_ROOT / "backend" / "evals" / "scenarios" / "not-exist" / "evals")
