#!/usr/bin/env bash
# v2 后端质量门禁——CI（Gitee Go）与本地共用同一脚本，本地可直接跑：
#   bash scripts/ci-gate.sh            # 基线 = HEAD~1
#   bash scripts/ci-gate.sh origin/v2  # PR 场景显式传基线
#
# 四道检查：
#   1) alembic 迁移单 head（离线，不连 DB）；
#   2) 全量 pytest（无 DB 环境自动跳过 DB 用例，与本地口径一致）；
#   3) ruff 只查基线以来的 backend 改动文件——仓库存量有数百条历史违规，
#      全量 ruff 会在第一天就红；按改动文件把关，存量治理另行立项。
#   4) 生产镜像依赖闭包断言（18/FR-1）：本地存在 qianzhi-backend 镜像时，
#      用 uv pip list（镜像内 uv venv 无 pip，既往踩坑）核对零 langchain/langgraph；
#      无镜像或未设 APP_IMAGE_TAG 时显式跳过——fail-closed 由 deploy-v2-remote.sh
#      的内核证据门（18/FR-4）兜底。
#
# 每次运行把结果（含退出码）落盘 output/ci-gate-last-run.txt——这是 18/FR-4
# 部署证据门引用的证据位②。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="${1:-HEAD~1}"
EVIDENCE="$ROOT/output/ci-gate-last-run.txt"
mkdir -p "$ROOT/output"

finish() {
  local code="$1"
  {
    echo "result=$([ "$code" -eq 0 ] && echo passed || echo failed)"
    echo "finished_at=$(date -Iseconds)"
    echo "base=$BASE"
    echo "git_head=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
  } >> "$EVIDENCE"
  exit "$code"
}
trap 'finish $?' EXIT

# uv 按锁文件创建/校验 venv；运行时镜像 Python 版本不足时 uv 会自举所需的
# >=3.12 解释器（backend pyproject 声明 requires-python >=3.12）。
command -v uv >/dev/null 2>&1 || python -m pip install --quiet uv

cd "$ROOT/backend"

echo "==> [1/5] alembic single-head check (base=$BASE)"
heads_file="$(mktemp)"
uv run --frozen alembic heads > "$heads_file"
head_count="$(grep -c '[0-9a-f]' "$heads_file" || true)"
if [ "$head_count" -ne 1 ]; then
  echo "FAIL: alembic must have exactly one head, found $head_count"
  cat "$heads_file"
  exit 1
fi
rm -f "$heads_file"

echo "==> [2/5] full pytest"
uv run --frozen python -m pytest tests -q

echo "==> [3/5] incremental ruff (changed py files since $BASE)"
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

echo "==> [4/5] production image dependency closure (18/FR-1)"
IMAGE_TAG="${APP_IMAGE_TAG:-}"
if [ -z "$IMAGE_TAG" ]; then
  echo "SKIP: APP_IMAGE_TAG not set, image closure assertion deferred to deploy kernel gate (18/FR-4)"
elif docker image inspect "qianzhi-backend:${IMAGE_TAG}" >/dev/null 2>&1; then
  closure="$(docker run --rm --entrypoint /usr/local/bin/uv "qianzhi-backend:${IMAGE_TAG}" \
    pip list --python /app/.venv/bin/python 2>/dev/null || true)"
  if printf '%s' "$closure" | grep -iE '^(langchain|langgraph)( +|$)'; then
    echo "FAIL: production image dependency closure contains upstream agent framework packages"
    exit 1
  fi
  echo "OK: qianzhi-backend:${IMAGE_TAG} dependency closure has no langchain/langgraph"
else
  echo "SKIP: local image qianzhi-backend:${IMAGE_TAG} not found, assertion deferred to deploy kernel gate (18/FR-4)"
fi


echo "==> [5/5] event-loop sync-blocking guard (v3.0.1 P6)"
python "$ROOT/scripts/event_loop_guard.py" "$ROOT/backend/app"
if [ $? -ne 0 ]; then
  echo "== ci-gate failed =="
  exit 1
fi
echo "== ci-gate passed (5 gates) =="
