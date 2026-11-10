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
#   3. 重建 web、backend、worker 容器（--no-deps 不触碰 db/redis/minio 等基础服务；
#      首次部署请按 README 用 compose up -d 全量启动，不要用本脚本）；
#   4. 在 qianzhi-backend 容器内把数据库升级到 Alembic head
#      （迁移晚于服务重启，存在新代码短暂跑在旧表结构上的窗口，与现行手工流程一致）。
#
# 环境变量（应急用，正常发版不要用）：
#   ALLOW_DOWNGRADE=1     允许部署低于当前已部署版本的 tag（回滚时显式声明）
#   APP_IMAGE_TAG=...     等价于位置参数，位置参数优先
#
# 注意：v2 相比 edu 多 rpa-worker、steel-browser 两个服务，不在本脚本更新范围内；
# 如需同步更新，参照第 2/3 步追加对应服务名。
# 版本号规则见 omc/references/release-versioning.md；实际映射登记在
# doc/product/00-版本与需求映射.md（发版后必须追加一行）。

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

# 三向验证：自动推导拒 / 显式指定放行 / 同版本重复部署放行
selftest() {
  local failed=0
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
  run_case "版本倒退被拒" "fail" "v2.3" "v2.4"
  run_case "显式升级放行" "ok"   "v2.5" "v2.4"
  run_case "同版本重复部署放行" "ok" "v2.4" "v2.4"
  run_case "回滚需显式声明" "ok" "v2.3" "v2.4" "1"
  run_case "首次部署无基线放行" "ok" "v2.4" ""
  run_case "浮动 tag 不参与比较" "ok" "v1" "v2.4"
  run_case "补丁号比较" "fail" "v2.4.1" "v2.4.2"
  if [[ "$failed" -ne 0 ]]; then
    echo "自测未通过" >&2
    return 1
  fi
  echo "自测全部通过（7/7）"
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

echo "==> [1/4] 拉取 web、backend 镜像（worker 共用 backend 镜像）"
compose pull web backend

echo "==> [2/4] 重建 web、backend、worker 容器（不动 db/redis 等基础服务）"
compose up -d --no-deps --force-recreate web backend worker

echo "==> [3/4] 数据库迁移升级到 Alembic head"
# 容器重建后马上 exec 可能撞上创建窗口，最多等 30 秒
for i in $(seq 1 15); do
  if docker exec qianzhi-backend true >/dev/null 2>&1; then
    break
  fi
  if [[ "$i" -eq 15 ]]; then
    echo "错误：qianzhi-backend 容器 30 秒内未就绪，请检查 compose logs backend" >&2
    exit 1
  fi
  sleep 2
done
docker exec qianzhi-backend uv run python -m alembic upgrade head

echo "==> [4/4] 部署完成，当前容器状态："
compose ps web backend worker

if [[ -n "$TAG" ]]; then
  cat <<EOF

==> 发版收尾（未自动执行，需人工确认后完成）：
    1) 在 doc/product/00-版本与需求映射.md 追加一行：
       | $TAG | $TAG | <构建提交> | <需求版本> | <覆盖需求号> | $(date '+%Y-%m-%d %H:%M') | 线上 |
    2) 若尚未打 tag：git tag -a $TAG <构建提交> -m "部署 $(date '+%Y-%m-%d %H:%M')；覆盖：<需求号>"
    3) 记录回滚点：上一个镜像 tag = ${CURRENT_TAG:-未读取到}
EOF
fi
