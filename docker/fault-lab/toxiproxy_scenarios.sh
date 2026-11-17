#!/usr/bin/env bash
# 18/FR-5 网络故障注入场景（toxiproxy REST API，禁止自研注入工具）。
#
# 前置：fault-lab compose 已起（toxiproxy + 主栈 db 可达），并在 toxiproxy 里
# 建好指向 qianzhi-db:5432 的代理（本脚本 reset 时自动补建）。
#
# 用法：bash fault-lab/toxiproxy_scenarios.sh <partition|latency|down|reset>
set -euo pipefail

API="http://127.0.0.1:8474"
PROXY="qianzhi-db-proxy"       # toxiproxy 内的代理名
LISTEN="0.0.0.0:16123"         # 容器内监听（compose 已映射到宿主 127.0.0.1:16123）
UPSTREAM="qianzhi-db:5432"     # 主栈 db（external default 网络）

api() { curl -sS -X "$1" "$API$2" ${3:+-d "$3"} -o /dev/null -w "%{http_code}"; }

ensure_proxy() {
  code="$(curl -sS -o /dev/null -w "%{http_code}" "$API/proxies/$PROXY" || true)"
  if [ "$code" != "200" ]; then
    api POST /proxies "{\"name\":\"$PROXY\",\"listen\":\"$LISTEN\",\"upstream\":\"$UPSTREAM\",\"enabled\":true}" >/dev/null
    echo "created proxy $PROXY -> $UPSTREAM"
  fi
}

case "${1:-}" in
  partition)
    # 网络分区：所有字节超时丢弃 → 连接建立失败 / 运行中断连
    ensure_proxy
    api POST "/proxies/$PROXY/toxics" '{"name":"partition","type":"timeout","attributes":{"timeout":0}}' >/dev/null
    echo "PARTITION ON：连接与读写全部超时（出口预期：连接失败拒绝 / 租约丢失 run_lease_lost，不静默卡死）"
    ;;
  latency)
    # 延迟注入：每方向 +2s → 不破坏语义，验证 deadline 收口不卡死
    ensure_proxy
    api POST "/proxies/$PROXY/toxics" '{"name":"slow_net","type":"latency","attributes":{"latency":2000}}' >/dev/null
    echo "LATENCY 2s ON（出口预期：慢成功或 deadline aborted，不许无限挂）"
    ;;
  down)
    # 代理整体禁用：等效上游不可达（连接拒绝）
    ensure_proxy
    api POST "/proxies/$PROXY" '{"enabled":false}' >/dev/null
    echo "PROXY DOWN：连接拒绝（出口预期：fail-closed 拒绝）"
    ;;
  reset)
    # 清空 toxics 并恢复代理，回到基线
    code="$(curl -sS -o /dev/null -w "%{http_code}" "$API/proxies/$PROXY" || true)"
    if [ "$code" = "200" ]; then
      api DELETE "/proxies/$PROXY/toxics/partition" >/dev/null 2>&1 || true
      api DELETE "/proxies/$PROXY/toxics/slow_net" >/dev/null 2>&1 || true
      api POST "/proxies/$PROXY" '{"enabled":true}' >/dev/null
    fi
    echo "RESET OK（基线恢复）"
    ;;
  *)
    echo "用法：$0 <partition|latency|down|reset>" >&2
    exit 1
    ;;
esac
