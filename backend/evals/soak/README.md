# 浸泡测试环境（18/FR-6）

Locust 整件引入（Apache-2.0，独立 uv 环境不进生产闭包）。三类混合负载对齐 FR-3 四场景出口：读多轮（6 份权重）、写+审批恢复（3 份）、预算护栏（1 份）。

## 用法

```bash
cd backend/evals/soak && uv sync
# 目标栈需可登录（ops 账号已落模型配置）：
SOAK_EMAIL=ops@qianzhi.local SOAK_PASSWORD='...' \
  uv run locust -f locustfile.py --headless -u 10 -r 2 --run-time 10m \
  --host http://localhost --csv ../../output/soak-run
# 浸泡后审计（经 toxiproxy 通道访问 bundle db）：
../../backend/.venv/Scripts/python.exe audit_soak.py \
  --dsn "postgresql://postgres:postgres@127.0.0.1:16123/qianzhi" \
  --schema qianzhi_agent_runtime --output ../../output/soak-audit-post.json
```

## 首轮基线（2026-11-18，5 并发 × 3 分钟，GLM glm-4-flash-250414）

- 2,800 请求，失败率 1.1%（32/2800）——**全部为上游限流 429（code 1302）**：GLM 免费档 QPS 上限；provider 重试消化了 168 次限流中的 136 次，重试耗尽后 500 属诚实失败。**结论：限流压力测试受制于测试通道配额，内核侧无缺陷**。
- 浸泡后审计（audit_soak.py）：卡死线程 0、租约残留 0、outbox 未收敛 0；快照体积 p50=731B / p95=1508B / max=1633B——抽取式压缩下无膨胀迹象。
- **体积异常增长阈值（PRD 待确认项）**：以 p95×10（≈15KB）与 max×10（≈16KB）为首轮告警线，夜间 soak 连续两周期超线才升级——登记到 roadmap FR-6。
- 24h 长稳：夜间排程（本地/测试机），接入 audit_soak 前后对照；本轮完成基础设施与首轮短浸泡，24h 周期待独立测试机窗口执行。
