#!/usr/bin/env bash
# 18/FR-5 DB 故障演练（整体宕机 / 主从切换 / 断会话），复用官方 postgres 镜像，
# 禁止自研断库工具。断单连接复用既有 pg_terminate_backend 模式（真实 PG 门禁同款）。
#
# 用法：bash fault-lab/pg_drill.sh <stop-primary|start-primary|promote|kill-sessions>
set -euo pipefail

PRIMARY="qianzhi-db"
REPLICA="qianzhi-db-replica"

case "${1:-}" in
  stop-primary)
    echo "==> 整体宕机：docker stop $PRIMARY"
    docker stop "$PRIMARY"
    echo "出口预期：运行中 run 落 failed 事件；残留死执行由下一条新消息自动清理（_clear_dead_execution）"
    ;;
  start-primary)
    echo "==> 恢复主库：docker start $PRIMARY"
    docker start "$PRIMARY"
    sleep 6
    docker exec "$PRIMARY" pg_isready -U postgres
    ;;
  promote)
    # 主从切换演练：把 replica 从「新主候选」提升为可写实例，观察旧 primary 会话
    # 的 fencing 语义（旧会话 check_owned 失败 → run_lease_lost，不双写）。
    echo "==> 启动/提升 $REPLICA 为独立新主"
    docker compose -f "$(dirname "$0")/../docker-compose.fault-lab.yaml" --profile fault-lab up -d db-replica
    sleep 6
    docker exec "$REPLICA" psql -U postgres -c "SELECT pg_is_in_recovery();" | grep -q f \
      || docker exec "$REPLICA" psql -U postgres -c "SELECT pg_promote()" >/dev/null
    echo "出口预期：旧 primary 会话在新 epoch 下被 fencing 拒绝（RunLeaseLostError → run_lease_lost 拒绝，不静默双写）"
    ;;
  kill-sessions)
    # 断掉主库上 qianzhi 应用的后端连接（模拟网络抖动级别的断连）
    echo "==> pg_terminate_backend 全量应用连接"
    docker exec "$PRIMARY" psql -U postgres -tAc \
      "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='qianzhi' AND pid <> pg_backend_pid();" \
      | grep -c t || true
    echo "出口预期：运行中 run 租约 check_owned 失败 → run_lease_lost 拒绝；副作用 uncertain 走对账"
    ;;
  *)
    echo "用法：$0 <stop-primary|start-primary|promote|kill-sessions>" >&2
    exit 1
    ;;
esac
