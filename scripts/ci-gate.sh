#!/usr/bin/env bash
# v2 后端质量门禁——CI（Gitee Go）与本地共用同一脚本，本地可直接跑：
#   bash scripts/ci-gate.sh            # 基线 = HEAD~1
#   bash scripts/ci-gate.sh origin/v2  # PR 场景显式传基线
#
# 三道检查：
#   1) alembic 迁移单 head（离线，不连 DB）；
#   2) 全量 pytest（无 DB 环境自动跳过 DB 用例，与本地口径一致）；
#   3) ruff 只查基线以来的 backend 改动文件——仓库存量有数百条历史违规，
#      全量 ruff 会在第一天就红；按改动文件把关，存量治理另行立项。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="${1:-HEAD~1}"

# uv 按锁文件创建/校验 venv；运行时镜像 Python 版本不足时 uv 会自举所需的
# >=3.12 解释器（backend pyproject 声明 requires-python >=3.12）。
command -v uv >/dev/null 2>&1 || python -m pip install --quiet uv

cd "$ROOT/backend"

echo "==> [1/3] alembic single-head check (base=$BASE)"
heads_file="$(mktemp)"
uv run --frozen alembic heads > "$heads_file"
head_count="$(grep -c '[0-9a-f]' "$heads_file" || true)"
if [ "$head_count" -ne 1 ]; then
  echo "FAIL: alembic must have exactly one head, found $head_count"
  cat "$heads_file"
  exit 1
fi
rm -f "$heads_file"

echo "==> [2/3] full pytest"
uv run --frozen python -m pytest tests -q

echo "==> [3/3] incremental ruff (changed py files since $BASE)"
changed_file="$(mktemp)"
git -C "$ROOT" diff --name-only --diff-filter=ACMR "$BASE" -- backend \
  | sed 's#^backend/##' | grep '\.py$' > "$changed_file" || true
if [ -s "$changed_file" ]; then
  echo "changed files:"
  sed 's/^/  /' "$changed_file"
  # shellcheck disable=SC2046
  uv run --frozen python -m ruff check $(cat "$changed_file")
else
  echo "no python changes, skip ruff"
fi
rm -f "$changed_file"

echo "== ci-gate passed =="
