#!/usr/bin/env bash
# 千智 v2 分支远程更新部署（在已部署的生产服务器上运行，非首次部署）
#
# 用法：bash scripts/deploy-v2-remote.sh [镜像tag]
#   带参数  ：以指定 tag 拉取 web/backend 镜像并部署（推荐，tag 必须在 git 中存在）
#             如：bash scripts/deploy-v2-remote.sh v2.4
#   不带参数：优先读 APP_IMAGE_TAG 环境变量；在 git 仓库内则按当前分支可达的最大
#             版本 tag 推导；两者都没有时拒绝执行（避免静默按默认 tag 部署造成降级）。
#   自测    ：bash scripts/deploy-v2-remote.sh --selftest
#             只跑版本防呆三向用例，不触 docker，可在任意机器执行。
#
# 前提：
#   - 服务器已按 docker/README.md「生产部署」流程用 docker-compose.bundle.yaml
#     启动整套栈（cd docker 后 compose up，未用自定义 -p 项目名）；
#   - docker/ 下已配置 .env（SECRET_KEY、POSTGRES_PASSWORD 等）；
#   - 已 docker login 镜像仓库；新镜像已由 scripts/build.ps1 -Push 推送。
#
# 步骤（按序执行，任一步失败立即中止）：
#   1. 版本防呆校验（tag 存在性 / 禁止版本倒退）；
#   2. 拉取 web、backend 最新镜像（worker 与 backend 共用镜像，无需单独 pull）；
#   3. 用新镜像执行一次性 migrations 服务，把数据库升级到 Alembic head；
#   4. 重建 web、backend、worker 容器（--no-deps 不触碰 db/redis/minio 等基础服务；
#      首次部署请按 README 用 compose up -d 全量启动，不要用本脚本）。
#   迁移先于服务重启，避免新代码短暂跑在旧表结构上；同一入口也用于首次部署
#   （bundle compose 的 migrations 服务），schema 唯一来源是 Alembic。
#
# 环境变量（应急用，正常发版不要用）：
#   ALLOW_DOWNGRADE=1     允许部署低于当前已部署版本的 tag（回滚时显式声明）
#   APP_IMAGE_TAG=...     等价于位置参数，位置参数优先
#
# 注意：v2 相比 edu 多 rpa-worker、steel-browser 两个服务，不在本脚本更新范围内；
# 如需同步更新，参照第 2/3 步追加对应服务名。
# 版本号规则见 omc 套件的 release-versioning.md（仓库外, 用户技能目录）；实际映射登记在
# docs/product/00-版本与需求映射.md（发版后必须追加一行）。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/../docker/docker-compose.bundle.yaml"
REPO_DIR="$SCRIPT_DIR/.."

ALLOW_DOWNGRADE="${ALLOW_DOWNGRADE:-0}"

# ---------------------------------------------------------------------------
# 版本号工具：唯一判定处，勿在别处重复实现比较逻辑
# 合法发布版本形如 v2.4 / v2.4.1；v1、latest 这类"浮动/分支名 tag"不参与比较。
# ---------------------------------------------------------------------------
VERSION_RE='^v([0-9]+)\.([0-9]+)(\.([0-9]+))?$'

is_version_tag() {
  [[ "$1" =~ $VERSION_RE ]]
}

tag_sort_key() {
  [[ "$1" =~ $VERSION_RE ]] || return 1
  printf '%d%03d%03d' "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "${BASH_REMATCH[4]:-0}"
}

# 目标版本低于已部署版本时失败；相等（重复部署）放行；无法比较时警告放行。
assert_not_downgrade() {
  local target="$1" current="$2"
  if [[ -z "$current" ]]; then
    echo "==> 未读到当前已部署版本，跳过防降级检查"
    return 0
  fi
  if ! is_version_tag "$target" || ! is_version_tag "$current"; then
    echo "警告：无法比较版本（目标=$target 当前=$current），跳过防降级检查；请确认这是有意为之" >&2
    return 0
  fi
  local t c
  t="$(tag_sort_key "$target")"
  c="$(tag_sort_key "$current")"
  if (( t < c )); then
    if [[ "$ALLOW_DOWNGRADE" == "1" ]]; then
      echo "警告：目标版本 $target 低于已部署 $current，ALLOW_DOWNGRADE=1 已显式放行" >&2
      return 0
    fi
    echo "错误：目标版本 $target 低于当前已部署版本 $current。" >&2
    echo "      确认要回滚请显式执行：ALLOW_DOWNGRADE=1 bash $0 $target" >&2
    return 1
  fi
  return 0
}

# 已部署版本：从运行中容器的镜像名尾部取 tag
current_deployed_tag() {
  docker inspect qianzhi-web --format '{{.Config.Image}}' 2>/dev/null | awk -F: '{print $NF}' || true
}

in_git_repo() {
  command -v git >/dev/null 2>&1 && git -C "$REPO_DIR" rev-parse --git-dir >/dev/null 2>&1
}

# ---------------------------------------------------------------------------
# 内核证据门（18/FR-4，v2.7.x 起生效，fail-closed）
#
# 模块 18 立项口径：18/FR-1~3 证据齐备前，v2.7.x 不 push 阿里云、不部署生产。
# 三证据位：
#   ① 差分基线报告（18/FR-2）：latest-report.json 的 generated_at 晚于内核收口提交；
#   ② 质量门禁证据（18/FR-1）：output/ci-gate-last-run.txt 最近一次 result=passed；
#   ③ 四场景真实端到端（18/FR-3）：映射表 18/FR-3 行状态已回填为「已完成」。
# 例外放行（应急口径，正常发版不要用）：KERNEL_GATE_EXCEPTION=1 且 GATE_APPROVER
# 与 GATE_REASON 三者齐备，缺一即拒；例外不替代证据，发版收尾须人工补台账。
# ---------------------------------------------------------------------------
KERNEL_REPORT="$REPO_DIR/backend/evals/upstream_alignment/latest-report.json"
KERNEL_GATE_EVIDENCE="$REPO_DIR/output/ci-gate-last-run.txt"
KERNEL_MAPPING="$REPO_DIR/docs/product/00-版本与需求映射.md"
KERNEL_CLOSURE_COMMIT="5e7d5dd3"

# 返回值：0=证据齐备；1=缺证据（problems 数组内容即缺位清单）。
kernel_gate() {
  local report_file="$1" evidence_file="$2" mapping_file="$3" closure_commit="$4"
  KERNEL_GATE_PROBLEMS=()

  # 证据位①：差分基线报告新鲜度（报告必须晚于内核收口提交重新生成）
  if [[ ! -f "$report_file" ]]; then
    KERNEL_GATE_PROBLEMS+=("证据位① 缺失：找不到差分基线报告 $report_file（18/FR-2 未随仓库携带或未重跑）")
  else
    local report_iso report_epoch commit_epoch
    report_iso="$(sed -n 's/.*"generated_at"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$report_file" | head -1)"
    report_epoch="$(date -d "$report_iso" +%s 2>/dev/null || echo 0)"
    commit_epoch="$(git -C "$REPO_DIR" log -1 --format=%ct "$closure_commit" 2>/dev/null || echo 0)"
    if [[ -z "$report_iso" || "$report_epoch" -eq 0 || "$commit_epoch" -eq 0 ]]; then
      KERNEL_GATE_PROBLEMS+=("证据位① 无法判定：差分基线报告 generated_at 或收口提交时间解析失败（report=$report_iso commit=$closure_commit）")
    elif (( report_epoch <= commit_epoch )); then
      KERNEL_GATE_PROBLEMS+=("证据位① 过期：差分基线报告生成时间（$report_iso）不晚于内核收口提交 $closure_commit——收口后必须重跑差分基线（18/FR-2）")
    fi
  fi

  # 证据位②：质量门禁最近一次通过
  if [[ ! -f "$evidence_file" ]]; then
    KERNEL_GATE_PROBLEMS+=("证据位② 缺失：找不到 ci-gate 证据文件 $evidence_file（先本地跑 bash scripts/ci-gate.sh）")
  else
    local last_result
    last_result="$(grep '^result=' "$evidence_file" 2>/dev/null | tail -1 || true)"
    if [[ "$last_result" != "result=passed" ]]; then
      KERNEL_GATE_PROBLEMS+=("证据位② 未过：ci-gate 最近一次结果为「${last_result:-未知}」，须全绿后再部署（18/FR-1）")
    fi
  fi

  # 证据位③：四场景真实端到端已回填映射表
  if [[ ! -f "$mapping_file" ]]; then
    KERNEL_GATE_PROBLEMS+=("证据位③ 缺失：找不到版本映射表 $mapping_file")
  elif ! grep -Eq '^\| 18/FR-3 .*\|[[:space:]]*已完成' "$mapping_file"; then
    KERNEL_GATE_PROBLEMS+=("证据位③ 未回填：映射表 18/FR-3 行仍非「已完成」——四场景真实端到端（多轮/审批恢复/断连租约/预算吃穷）须先闭环并回填运行 ID（18/FR-3）")
  fi

  return $(( ${#KERNEL_GATE_PROBLEMS[@]} > 0 ? 1 : 0 ))
}


# 三向验证：自动推导拒 / 显式指定放行 / 同版本重复部署放行
selftest() {
  local failed=0 total=0
  run_case() {
    local name="$1" expected="$2" target="$3" current="$4" allow="${5:-0}"
    local rc=0
    ( ALLOW_DOWNGRADE="$allow"; assert_not_downgrade "$target" "$current" ) >/dev/null 2>&1 || rc=$?
    local got="ok"
    [[ "$rc" -ne 0 ]] && got="fail"
    if [[ "$got" == "$expected" ]]; then
      echo "PASS  $name（$target vs $current → $got）"
    else
      echo "FAIL  $name（$target vs $current → 期望 $expected，实际 $got）"
      failed=1
    fi
  }
  total=$((total+7))
  run_case "版本倒退被拒" "fail" "v2.3" "v2.4"
  run_case "显式升级放行" "ok"   "v2.5" "v2.4"
  run_case "同版本重复部署放行" "ok" "v2.4" "v2.4"
  run_case "回滚需显式声明" "ok" "v2.3" "v2.4" "1"
  run_case "首次部署无基线放行" "ok" "v2.4" ""
  run_case "浮动 tag 不参与比较" "ok" "v1" "v2.4"
  run_case "补丁号比较" "fail" "v2.4.1" "v2.4.2"

  # 内核证据门（18/FR-4）用例：注入临时证据文件，验证三证据位判定
  local tmp evidence mapping fresh_report stale_report done_row
  tmp="$(mktemp -d)"
  fresh_report="$tmp/fresh.json"
  stale_report="$tmp/stale.json"
  evidence="$tmp/ci-gate.txt"
  mapping="$tmp/mapping.md"
  printf '{"generated_at": "%s"}\n' "$(date -Iseconds)" > "$fresh_report"
  printf '{"generated_at": "2026-09-03T07:09:53+00:00"}\n' > "$stale_report"
  printf 'result=passed\nfinished_at=%s\n' "$(date -Iseconds)" > "$evidence"
  done_row='| 18/FR-3 新内核真实端到端四场景 | P0 | 运行 ID 回填 | 已完成：S1/S2/S3/S4 passed |'
  gate_case() {
    local name="$1" expected="$2" report="$3" gate_evidence="$4" gate_mapping="$5"
    local rc=0
    kernel_gate "$report" "$gate_evidence" "$gate_mapping" "HEAD" >/dev/null 2>&1 || rc=$?
    local got="ok"
    [[ "$rc" -ne 0 ]] && got="fail"
    if [[ "$got" == "$expected" ]]; then
      echo "PASS  $name（→ $got）"
    else
      echo "FAIL  $name（→ 期望 $expected，实际 $got；缺位：${KERNEL_GATE_PROBLEMS[*]}）"
      failed=1
    fi
  }
  printf '| 16/FR-9 x | P0 | y | 已完成 |\n%s\n' "$done_row" > "$mapping"
  total=$((total+6))
  gate_case "证据门：三证据齐备放行" "ok" "$fresh_report" "$evidence" "$mapping"
  gate_case "证据门：报告过期被拒" "fail" "$stale_report" "$evidence" "$mapping"
  gate_case "证据门：报告缺失被拒" "fail" "$tmp/missing.json" "$evidence" "$mapping"
  gate_case "证据门：ci-gate 证据缺失被拒" "fail" "$fresh_report" "$tmp/no-evidence.txt" "$mapping"
  printf 'result=failed\n' > "$tmp/ci-failed.txt"
  gate_case "证据门：ci-gate 未绿被拒" "fail" "$fresh_report" "$tmp/ci-failed.txt" "$mapping"
  printf '| 16/FR-9 x | P0 | y | 已完成 |\n' > "$mapping"
  gate_case "证据门：四场景未回填被拒" "fail" "$fresh_report" "$evidence" "$mapping"
  rm -rf "$tmp"

  if [[ "$failed" -ne 0 ]]; then
    echo "自测未通过" >&2
    return 1
  fi
  echo "自测全部通过（$total 项，含内核证据门 6 项）"
}

if [[ "${1:-}" == "--selftest" ]]; then
  selftest
  exit $?
fi

if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "错误：找不到 $COMPOSE_FILE，请在仓库目录内运行本脚本" >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "错误：需要 Docker Compose v2（docker compose 子命令不可用）" >&2
  exit 1
fi

compose() { docker compose -f "$COMPOSE_FILE" "$@"; }

# ---------------------------------------------------------------------------
# 目标 tag 解析：显式参数 > APP_IMAGE_TAG > git 推导 > 拒绝
# 顺序不可改：显式指定永远优先，自动推导只在别无选择时兜底。
# ---------------------------------------------------------------------------
TAG="${1:-}"
if [[ -n "$TAG" ]]; then
  echo "==> 目标 tag（位置参数）：$TAG"
elif [[ -n "${APP_IMAGE_TAG:-}" ]]; then
  TAG="$APP_IMAGE_TAG"
  echo "==> 目标 tag（环境变量 APP_IMAGE_TAG）：$TAG"
elif in_git_repo; then
  TAG="$(git -C "$REPO_DIR" tag -l --merged HEAD 'v[0-9]*' | grep -E "$VERSION_RE" | sort -V | tail -1 || true)"
  if [[ -z "$TAG" ]]; then
    echo "错误：当前分支没有可用的版本 tag，请显式指定，如：bash $0 v2.4" >&2
    exit 1
  fi
  echo "==> 目标 tag（按当前分支可达 tag 推导）：$TAG"
else
  echo "错误：无法确定要部署的版本。请显式指定 tag，如：bash $0 v2.4" >&2
  echo "      生产 compose 已不再提供默认 tag（不再回落到 v1/latest），无 tag 无法部署。" >&2
  exit 1
fi

# tag 存在性：git 里没有的版本号不允许部署（避免无法追溯）
if [[ -n "$TAG" ]] && in_git_repo; then
  if ! git -C "$REPO_DIR" rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
    echo "错误：tag $TAG 在 git 中不存在。请先构建并打 annotated tag，再部署。" >&2
    exit 1
  fi
fi

# 版本倒退防护
CURRENT_TAG="$(current_deployed_tag)"
if [[ -n "$TAG" ]]; then
  echo "==> 当前已部署 tag：${CURRENT_TAG:-未读取到}"
  assert_not_downgrade "$TAG" "$CURRENT_TAG"
  export APP_IMAGE_TAG="$TAG"
fi

echo "==> 内核证据门（18/FR-4）：核对收口/重基线/四场景三证据位"
if kernel_gate "$KERNEL_REPORT" "$KERNEL_GATE_EVIDENCE" "$KERNEL_MAPPING" "$KERNEL_CLOSURE_COMMIT"; then
  echo "    三证据位齐备：差分基线新鲜、ci-gate 全绿、四场景已回填"
else
  if [[ "${KERNEL_GATE_EXCEPTION:-0}" == "1" ]]; then
    if [[ -n "${GATE_APPROVER:-}" && -n "${GATE_REASON:-}" ]]; then
      echo "警告：内核证据门例外放行（拍板人=$GATE_APPROVER；理由=$GATE_REASON）" >&2
      echo "      例外不替代证据：发版收尾必须把本条例外与理由补进 docs/product/00-版本与需求映射.md 台账" >&2
    else
      echo "错误：例外放行必须同时提供 KERNEL_GATE_EXCEPTION=1、GATE_APPROVER 与 GATE_REASON（缺一即拒）" >&2
      printf '  - %s\n' "${KERNEL_GATE_PROBLEMS[@]}" >&2
      exit 1
    fi
  else
    echo "错误：内核证据门未过，部署被拒绝（18/FR-4 fail-closed）。缺位清单：" >&2
    printf '  - %s\n' "${KERNEL_GATE_PROBLEMS[@]}" >&2
    echo "      补齐证据后重试；确需例外放行：KERNEL_GATE_EXCEPTION=1 GATE_APPROVER=<拍板人> GATE_REASON=<理由> bash $0 $TAG" >&2
    exit 1
  fi
fi

echo "==> [1/4] 拉取 web、backend 镜像（worker 共用 backend 镜像）"
compose pull web backend

echo "==> [2/4] 用新镜像执行数据库迁移（先于服务重启）"
# 一次性容器，与首次部署的 migrations 服务同一入口（镜像自带 Alembic 脚本，
# Dockerfile 构建期已断言）。--no-deps 不动 db/redis/minio 等基础服务；
# 迁移失败立即中止发版，不会让新代码跑在旧表结构上。
if ! compose run --rm --no-deps migrations; then
  echo "错误：数据库迁移失败，业务容器未重建；请检查迁移输出与 compose logs db。" >&2
  exit 1
fi

echo "==> [3/4] 重建 web、backend、worker 容器（不动 db/redis 等基础服务）"
compose up -d --no-deps --force-recreate web backend worker

echo "==> [4/4] 部署完成，当前容器状态："
compose ps web backend worker

if [[ -n "$TAG" ]]; then
  cat <<EOF

==> 发版收尾（未自动执行，需人工确认后完成）：
    1) 在 docs/product/00-版本与需求映射.md 追加一行：
       | $TAG | $TAG | <构建提交> | <需求版本> | <覆盖需求号> | $(date '+%Y-%m-%d %H:%M') | 线上 |
    2) 若尚未打 tag：git tag -a $TAG <构建提交> -m "部署 $(date '+%Y-%m-%d %H:%M')；覆盖：<需求号>"
    3) 记录回滚点：上一个镜像 tag = ${CURRENT_TAG:-未读取到}
EOF
fi
