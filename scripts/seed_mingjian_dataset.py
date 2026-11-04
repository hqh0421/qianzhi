"""把 agent-scenarios 评测任务集固化为明鉴（MingJian/Opik）Dataset。

期一 RSI 集成件（契约：MingJian docs/qianzhi-evaluation/QIANZHI_HARNESS_RSI_DESIGN_V1.md §5.4）。

行为：
  1. 读取场景包 evals/ 下的 tasks-*.yaml 与 rubrics-*.yaml；
  2. 把 rubric 内容解析进每条任务（expectedOutcome.rubricSnapshot），使 Dataset item
     自包含——成对盲评 Judge 只读 item 即可渲染评分维度，无需回查仓库；
  3. 写入明鉴 Dataset（命名 rsi-<场景>-golden-<内容hash8>，幂等：
     同名同内容跳过；同名不同内容报错要求提升版本，不覆盖历史）。

用法（使用明鉴 python-backend 的 venv，自带 opik SDK；明鉴栈需已启动）：
  python seed_mingjian_dataset.py --dry-run
  python seed_mingjian_dataset.py                       # 默认 research 场景包
  python seed_mingjian_dataset.py --scenario knowledge  # 其他场景包

环境变量：
  MINGJIAN_HOST      明鉴入口，默认 http://127.0.0.1:5173/api（前端代理）
  MINGJIAN_WORKSPACE 工作区，默认 default
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCENARIOS_ROOT = REPO_ROOT / "agent-scenarios"

DATASET_NAME_TEMPLATE = "rsi-{scenario}-golden-{hash8}"


def _load_yaml_list(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        content = yaml.safe_load(f) or []
    if not isinstance(content, list):
        raise SystemExit(f"{path}: 顶层应为 YAML 列表")
    return content


def _load_bundle(evals_dir: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    tasks: List[Dict[str, Any]] = []
    rubrics: Dict[str, Dict[str, Any]] = {}
    for name in sorted(os.listdir(evals_dir)):
        if not name.endswith((".yaml", ".yml")):
            continue
        entries = _load_yaml_list(evals_dir / name)
        for entry in entries:
            if "rubricId" in entry:
                rubrics[entry["rubricId"]] = entry
            elif "caseId" in entry:
                tasks.append(entry)
            else:
                raise SystemExit(f"{evals_dir / name}: 条目缺少 caseId/rubricId: {entry!r:.120}")
    if not tasks:
        raise SystemExit(f"{evals_dir}: 未找到任何任务条目（caseId）")
    return tasks, rubrics


def _build_items(tasks: List[Dict[str, Any]], rubrics: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for task in tasks:
        outcome = task.get("expectedOutcome") or {}
        rubric_refs = outcome.get("rubricRefs") or []
        missing = [ref for ref in rubric_refs if ref not in rubrics]
        if missing:
            raise SystemExit(f"{task['caseId']}: rubricRefs 未定义: {missing}")
        item: Dict[str, Any] = {
            "caseId": task["caseId"],
            "category": task.get("category", "uncategorized"),
            "userMessage": task["userMessage"],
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
        items.append(item)
    return items


def _content_hash(items: List[Dict[str, Any]]) -> str:
    canonical = json.dumps(sorted(items, key=lambda x: x["caseId"]), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]


def _signature_from_items(items: List[Dict[str, Any]]) -> str:
    return json.dumps(
        sorted(items, key=lambda x: x.get("caseId", "")),
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )


def _dataset_signature(dataset: Any) -> str:
    return _signature_from_items(list(dataset.get_items()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", default="research", help="agent-scenarios 下的场景包名")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不写明鉴")
    args = parser.parse_args()

    evals_dir = SCENARIOS_ROOT / args.scenario / "evals"
    if not evals_dir.is_dir():
        raise SystemExit(f"场景包 evals 目录不存在: {evals_dir}")

    tasks, rubrics = _load_bundle(evals_dir)
    items = _build_items(tasks, rubrics)
    hash8 = _content_hash(items)
    dataset_name = DATASET_NAME_TEMPLATE.format(scenario=args.scenario, hash8=hash8)

    splits = {tag: sum(1 for t in tasks if tag in t.get("tags", [])) for tag in ("train", "validation", "holdout")}
    print(f"场景包: {args.scenario}  任务: {len(items)} 条  rubric: {len(rubrics)} 个  分集: {splits}")
    print(f"Dataset: {dataset_name}")

    if args.dry_run:
        print("dry-run：不写入。")
        return

    import opik  # 延迟导入：dry-run 无需 SDK

    host = os.environ.get("MINGJIAN_HOST", "http://127.0.0.1:5173/api")
    workspace = os.environ.get("MINGJIAN_WORKSPACE", "default")
    client = opik.Opik(host=host, workspace=workspace)

    existing = None
    try:
        existing = client.get_dataset(dataset_name)
    except Exception:
        existing = None

    if existing is not None:
        current = _dataset_signature(existing)
        wanted = _signature_from_items(items)
        if current == wanted:
            print(f"已存在且内容一致，跳过：{dataset_name} (id={existing.dataset_id})")
            return
        raise SystemExit(
            f"Dataset {dataset_name} 已存在但内容不同——请提升任务集版本 tag（如 v0→v1）"
            "并新建 tasks-vN.yaml，历史 Dataset 不可覆盖。"
        )

    dataset = client.create_dataset(name=dataset_name)
    dataset.insert(items)
    print(f"已写入 Dataset：{dataset_name} (id={dataset.dataset_id})，{len(items)} 条。")


if __name__ == "__main__":
    sys.exit(main())
