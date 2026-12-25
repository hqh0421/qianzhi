"""把 backend/evals/scenarios 评测任务集固化到明鉴（MingJian/Opik）Dataset。

期一 RSI 集成件（契约：明鉴 docs/qianzhi-evaluation/QIANZHI_HARNESS_RSI_DESIGN_V1.md §5.4）。

实现说明：解析与归约复用 `backend/app/integrations/mingjian/dataset.py`，
写入复用 `client.py`。这里只是 CLI，不重复实现任何协议细节——否则脚本与
后端会各错一遍。

幂等语义：Dataset 名带任务集内容哈希（`rsi-<场景>-golden-<hash8>`）。
内容变了就是新 Dataset，历史实验引用的题目集不会被就地改写。

用法（明鉴栈需已启动；地址默认取 MINGJIAN_API_BASE_URL 或 localhost:8080/api）：
  python scripts/seed_mingjian_dataset.py --dry-run          # 只打印计划，不联网
  python scripts/seed_mingjian_dataset.py --probe            # 只探测连通性与契约
  python scripts/seed_mingjian_dataset.py                    # 写入 research 场景包
  python scripts/seed_mingjian_dataset.py --scenario knowledge --project qianzhi-rsi

环境变量：
  MINGJIAN_API_BASE_URL   默认 http://localhost:8080/api
  MINGJIAN_WORKSPACE      默认 default
  MINGJIAN_API_KEY        自托管无鉴权时留空
  MINGJIAN_PROJECT_NAME   默认 qianzhi-rsi（空字符串表示工作区级 Dataset）
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.integrations.mingjian.client import MingjianClient  # noqa: E402
from app.integrations.mingjian.dataset import (  # noqa: E402
    TaskBundleError,
    build_dataset_items,
    dataset_name,
    load_task_bundle,
    split_counts,
)
from app.integrations.mingjian.errors import MingjianError  # noqa: E402

SCENARIOS_ROOT = REPO_ROOT / "backend" / "evals" / "scenarios"
DEFAULT_BASE_URL = "http://localhost:8080/api"


def _build_client(args: argparse.Namespace) -> MingjianClient:
    return MingjianClient(
        args.base_url,
        workspace=args.workspace,
        api_key=os.environ.get("MINGJIAN_API_KEY", ""),
        project_name=args.project,
        timeout=args.timeout,
        allow_private_network=True,
    )


async def _run(args: argparse.Namespace) -> int:
    client = _build_client(args)

    if args.probe:
        info = await client.probe()
        print(f"明鉴可达：{info['base_url']}（workspace={info['workspace']}）")
        return 0

    evals_dir = SCENARIOS_ROOT / args.scenario / "evals"
    tasks, rubrics = load_task_bundle(evals_dir)
    items = build_dataset_items(tasks, rubrics)
    name = dataset_name(args.scenario, items)

    print(
        f"场景包: {args.scenario}  任务: {len(items)} 条  rubric: {len(rubrics)} 个  "
        f"分集: {split_counts(tasks)}"
    )
    print(f"Dataset: {name}")

    if args.dry_run:
        print("dry-run：不写入。")
        return 0

    ref = await client.ensure_dataset(
        name,
        items=items,
        description=(
            f"千智 {args.scenario} 子代理 golden set"
            f"（内容哈希 {name.rsplit('-', 1)[-1]}）"
        ),
    )
    state = "新建" if ref.created else "已存在（内容一致，未改动）"
    print(f"Dataset {state}：{name} (id={ref.dataset_id})，{len(items)} 条。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", default="research", help="backend/evals/scenarios 下的场景包名")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不联网")
    parser.add_argument("--probe", action="store_true", help="只探测明鉴连通性与契约")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("MINGJIAN_API_BASE_URL", DEFAULT_BASE_URL),
        help="明鉴 API 基址（含 /api 前缀）",
    )
    parser.add_argument("--workspace", default=os.environ.get("MINGJIAN_WORKSPACE", "default"))
    parser.add_argument(
        "--project",
        default=os.environ.get("MINGJIAN_PROJECT_NAME", "qianzhi-rsi"),
        help="明鉴项目名；空字符串表示工作区级 Dataset",
    )
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    try:
        return asyncio.run(_run(args))
    except TaskBundleError as exc:
        print(f"任务集不合契约：{exc}", file=sys.stderr)
        return 2
    except MingjianError as exc:
        print(f"明鉴对接失败：{exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
