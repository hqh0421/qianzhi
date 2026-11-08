#!/usr/bin/env bash
# 千智 v2 分支远程更新部署（在已部署的生产服务器上运行，非首次部署）
#
# 用法：bash scripts/deploy-v2-remote.sh [镜像tag]
#   不带参数：按 docker-compose.bundle.yaml 声明的 tag 拉取（默认）
#   带参数  ：以指定 tag 拉取 web/backend 镜像并部署
#             （worker 共用 backend 镜像；build.ps1 锁步发布，两者同 tag），
#             如：bash scripts/deploy-v2-remote.sh v1.2
#
# 前提：
#   - 服务器已按 docker/README.md「生产部署」流程用 docker-compose.bundle.yaml
#     启动整套栈（cd docker 后 compose up，未用自定义 -p 项目名）；
#   - docker/ 下已配置 .env（SECRET_KEY、POSTGRES_PASSWORD 等）；
#   - 已 docker login 镜像仓库；新镜像已由 scripts/build.ps1 -Push 推送
#     （v2 生产镜像 tag：v1）。
#
# 步骤（按序执行，任一步失败立即中止）：
#   1. 拉取 web、backend 最新镜像（worker 与 backend 共用镜像，无需单独 pull）；
#   2. 重建 web、backend、worker 容器（--no-deps 不触碰 db/redis/minio 等基础服务；
#      首次部署请按 README 用 compose up -d 全量启动，不要用本脚本）；
#   3. 在 qianzhi-backend 容器内把数据库升级到 Alembic head
#      （迁移晚于服务重启，存在新代码短暂跑在旧表结构上的窗口，与现行手工流程一致）。
#
# 注意：v2 相比 edu 多 rpa-worker、steel-browser 两个服务，不在本脚本更新范围内；
# 如需同步更新，参照第 1/2 步追加对应服务名。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/../docker/docker-compose.bundle.yaml"

if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "错误：找不到 $COMPOSE_FILE，请在仓库目录内运行本脚本" >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "错误：需要 Docker Compose v2（docker compose 子命令不可用）" >&2
  exit 1
fi

compose() { docker compose -f "$COMPOSE_FILE" "$@"; }

# 可选参数 1：镜像 tag。传了则导出 APP_IMAGE_TAG，覆盖 bundle compose 里的
# ${APP_IMAGE_TAG:-默认tag}；不传则完全按 compose 文件声明走。只对本次部署生效，
# compose 文件仍是长期事实源（正式换版时应同步更新 compose 或服务器 .env）。
TAG="${1:-}"
if [[ -n "$TAG" ]]; then
  export APP_IMAGE_TAG="$TAG"
  echo "==> 使用指定镜像 tag：$TAG"
else
  echo "==> 未指定镜像 tag，按 docker-compose.bundle.yaml 声明拉取"
fi

echo "==> [1/3] 拉取 web、backend 最新镜像（worker 共用 backend 镜像）"
compose pull web backend

echo "==> [2/3] 重建 web、backend、worker 容器（不动 db/redis 等基础服务）"
compose up -d --no-deps --force-recreate web backend worker

echo "==> [3/3] 数据库迁移升级到 Alembic head"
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

echo "==> 部署完成，当前容器状态："
compose ps web backend worker
