# 宁波银行外汇询价辅助（nbyh_whxjfz）

## 业务场景解读

### 背景

本场景模拟银行外汇交易业务中的**即期/远期结售汇**全流程。银行交易员通过 AI 智能体辅助完成客户外汇交易，涵盖询价、报价、锁价、风控审查、成交执行等核心环节。

该场景迁移自「宁波外汇辅助交易 POC」项目，原项目使用 LangChain Deep Agents + MySQL 实现了一套完整的外汇交易智能体系统。本 Mock 服务将其三大后端模拟引擎（定价/风控/成交）移植为 TypeScript 内存实现，无需数据库依赖。

### 核心业务流程

```text
交易员发起询价 → 定价引擎报价 → 快速偏离度校验 → 锁价（2分钟有效）
→ 完整合规审查 → [风控通过] → 人工确认成交
                              → [风控告警] → 主管审核 → 通过/拒绝
                              → [风控拦截] → 交易终止
```

### 关键业务规则

1. **定价机制**：基准中间价 + 随机市场波动（随机游走 + 均值回归） + 做市商风险点差（随市场异动自动扩大）
2. **风控分层**：锁价前快速校验（仅价格偏离度，秒级响应） → 锁价后完整审查（偏离度 + AML + 客户风险 + 操作员额度 + 大额复核）
3. **双人复核**：大额交易（≥1000万）或操作员超权交易，需要主管（permission_level ≥ 3）复核，且复核人不能是操作员本人
4. **锁价时效**：锁价后 2 分钟内必须成交，过期需重新询价
5. **幂等保护**：同一询价重复锁价/成交返回已有结果，不重复执行
6. **黑天鹅模拟**：可注入市场极端波动，用于演练风控触发和点差扩大场景

### 数据角色

| 角色 | 操作员 | 权限级别 | 交易额度 |
|------|--------|---------|---------|
| 初级交易员 | op_001 张伟 | 1 | ≤500 万 |
| 高级交易员 | op_002 李娜 | 2 | ≤5000 万 |
| 主管 | op_003 王强 | 3 | 不限 |
| 交易员 | op_004 赵敏 | 1 | ≤1000 万 |
| 交易员 | op_005 钱鑫 | 1 | ≤800 万 |

| 客户类型 | 示例 | 风险等级 |
|---------|------|---------|
| 正常客户 | 宁波海畅外贸、奥克斯电气 | 低 |
| 关注客户 | 上海中信国际贸易、均胜电子 | 中 |
| 高风险客户 | 深圳前海贸易 | 高 |
| 黑名单客户 | badcorp、sanctioned_entity | AML 拦截 |

## 技术架构

### 架构设计

```text
┌─────────────────────────────────────────────────────────┐
│                   Mock Server (Express)                  │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │              Scenario Router                     │    │
│  │  X-Mock-Scenario: nbyh_whxjfz → /api/forex/*           │    │
│  └────────────────────┬────────────────────────────┘    │
│                       │                                  │
│  ┌────────────────────▼────────────────────────────┐    │
│  │           handler.ts (编程式路由)                 │    │
│  │                                                  │    │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────────┐  │    │
│  │  │ 定价引擎  │  │ 风控引擎  │  │  成交引擎    │  │    │
│  │  │ (pricing) │  │  (risk)  │  │   (deal)     │  │    │
│  │  │          │  │          │  │              │  │    │
│  │  │ 随机游走  │  │ 偏离度   │  │  锁价/幂等   │  │    │
│  │  │ 均值回归  │  │ AML     │  │  权限校验    │  │    │
│  │  │ 风险点差  │  │ 大额复核 │  │  双人复核    │  │    │
│  │  │ 冲击注入  │  │ 客户风险 │  │  过期检查    │  │    │
│  │  └──────────┘  └──────────┘  └──────────────┘  │    │
│  │                                                  │    │
│  │  ┌──────────────────────────────────────────┐   │    │
│  │  │           内存状态层                       │   │    │
│  │  │  inquiries[] | locks[] | trades[]         │   │    │
│  │  │  riskLogs[]  | marketState{}              │   │    │
│  │  └──────────────────────────────────────────┘   │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │              data.ts (种子数据)                   │    │
│  │  customers(12) | operators(5) | fxRates(15)     │    │
│  │  riskRules(5)                                  │    │
│  └─────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────┘
```

### 与原 POC 的对应关系

| 原 POC 模块 | Mock 迁移 | 差异说明 |
|------------|----------|---------|
| `mock/pricing.py` (Python + MySQL) | `handler.ts` 市场模拟引擎 | MySQL `fx_rate` 表 → `data.ts` 内存数据；线程锁 → 单线程无需锁 |
| `mock/risk.py` (Python + MySQL) | `handler.ts` 风控引擎 | `risk_rule` 表缓存 → `data.ts` 静态规则；审计日志 → `riskLogs[]` 内存数组 |
| `mock/deal.py` (Python + MySQL) | `handler.ts` 成交引擎 | 事务保护 → 内存顺序执行；`lock_price_log` 表 → `locks[]` 数组 |
| `db/forex_poc.sql` (MySQL) | `data.ts` 种子数据 | 12 客户、5 操作员、15 汇率、5 规则，覆盖正常/高风险/AML 场景 |
| `app/server.py` (FastAPI SSE) | 不迁移 | SSE 对话流和 LangGraph 智能体编排属于平台层，不属于 Mock 范围 |

### 状态管理

所有业务状态保存在内存中，服务重启后重置。提供 `POST /api/forex/reset` 接口用于演示复位。

状态包含：
- `inquiries[]` — 询价记录（报价、锁价、成交、撤回状态流转）
- `locks[]` — 锁价记录（含过期时间）
- `riskLogs[]` — 风控检查日志（快速校验 + 完整审查）
- `trades[]` — 成交记录
- `marketState{}` — 各币种/期限的实时中间价状态（随机游走）

## 模拟接口清单

### 市场类

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/forex/market/snapshot` | GET | 全币种期限实时行情快照（只读，不推进中间价） |
| `/api/forex/market/shock` | POST | 注入市场极端波动，模拟黑天鹅事件 |

### 基础数据类

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/forex/customers` | GET | 客户查询（支持 keyword 模糊搜索） |
| `/api/forex/operators` | GET | 操作员列表（含权限级别和额度） |

### 交易流程类

| 接口 | 方法 | 说明 | 请求体 |
|------|------|------|--------|
| `/api/forex/quote` | POST | 询价报价 | `{currency, tenor, direction, amount, customer_id, operator_id}` |
| `/api/forex/lock` | POST | 锁价（含快速偏离度校验，幂等） | `{inquiry_id, operator_id}` |
| `/api/forex/risk-check` | POST | 完整合规审查（偏离度+AML+客户风险+额度+大额） | `{inquiry_id}` |
| `/api/forex/deal` | POST | 成交执行（权限+双人复核+幂等+过期检查） | `{inquiry_id, reviewer_id?, operator_id}` |

### 审核与管理类

| 接口 | 方法 | 说明 | 请求体 |
|------|------|------|--------|
| `/api/forex/cancel-lock` | POST | 撤回锁价 | `{inquiry_id?}` |
| `/api/forex/reject` | POST | 主管审核拒绝 | `{inquiry_id, reviewer_id, reason?}` |
| `/api/forex/trades` | GET | 成交历史 | `?limit=50` |
| `/api/forex/pending-review` | GET | 锁价及审核历史（含待审核原因标记） | — |
| `/api/forex/reset` | POST | 重置所有场景数据（演示复位） | — |

### 调用示例

```bash
# 1. 查看行情
curl http://localhost:4100/api/forex/market/snapshot

# 2. 询价：USD/CNY 即期买入 200 万
curl -X POST http://localhost:4100/api/forex/quote \
  -H "Content-Type: application/json" \
  -H "X-Mock-Scenario: nbyh_whxjfz" \
  -d '{"currency":"USD/CNY","direction":"BUY","amount":200,"customer_id":"client_001","operator_id":"op_001"}'

# 3. 锁价（用上一步返回的 inquiry_id）
curl -X POST http://localhost:4100/api/forex/lock \
  -H "Content-Type: application/json" \
  -d '{"inquiry_id":1,"operator_id":"op_001"}'

# 4. 风控审查
curl -X POST http://localhost:4100/api/forex/risk-check \
  -H "Content-Type: application/json" \
  -d '{"inquiry_id":1}'

# 5. 成交
curl -X POST http://localhost:4100/api/forex/deal \
  -H "Content-Type: application/json" \
  -d '{"inquiry_id":1,"operator_id":"op_001"}'

# 6. 模拟黑天鹅：USD/CNY 注入 100 点跳变
curl -X POST http://localhost:4100/api/forex/market/shock \
  -H "Content-Type: application/json" \
  -d '{"currency":"USD/CNY","pips":100}'
```
