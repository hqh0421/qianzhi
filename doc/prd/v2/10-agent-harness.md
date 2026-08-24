# V2 Agent Harness 与场景化高码开发产品规划

版本：V1.0

更新时间：2026-08-20

状态：Phase 1 骨架已实现（backend/app/core/agent/harness/、MockBackend、forex-assistant 场景包、run-scenario）

前置能力：

- [V1 超级智能体架构基线](../../tech/AGENT_V1_ARCHITECTURE_BASELINE.md)
- [Agent Runtime 技术实现](../../tech/AGENT_TECH_IMPLEMENTATION.md)
- [V2 高码子智能体开发与同步](09-agent-code-development.md)
- [Mock 服务与演示中心](../MOCK_DEMO_CENTER.md)

技术方案：[千智 Agent Harness 技术架构方案](../../tech/AGENT_HARNESS_ARCHITECTURE.md)

---

## 1. 模块定位

### 1.1 当前定位（V1 验证阶段）

Agent Harness 是千智平台面向**开发者**的一层组装器：它把模型、工具、mock 业务系统、子智能体、Skill、评测用例打包成可快速运行、可演示、可回归验证的 **Agent 场景包**。当前首要服务内部交付团队和客户演示，降低搭建一个端到端智能体场景的门槛。

### 1.2 演进方向（V2 生产化）

Agent Harness 逐步发展为千智的**官方高码开发入口**：

- 一个 `create_agent()` 函数即可创建并运行智能体
- 场景包升级为正式的 Agent Package，支持版本、发布、回滚
- 与 Mock 服务、Skill Runner、工作区资源深度集成
- 演示中心直接消费场景包，实现“一键演示”
- 为高码开发者提供 CLI/SDK：`qianzhi agent init/test/push`

### 1.3 与现有模块的关系

| 模块 | 关系 |
| :--- | :--- |
| Agent Runtime | Harness 复用并组装 Runtime，不替换 |
| 子智能体框架 | Harness 扩展声明式子智能体规范 |
| Mock Server | Harness 通过 MockBackend 调用 mock 接口 |
| Skill Runner | Harness 通过 SkillsMiddleware / SandboxBackend 调用 Skill |
| 工作区资源 | Harness 通过 WorkspaceBackend 调用数据表、文件、知识库 |
| 演示中心 | 消费 Harness 场景包，提供一键演示 UI |
| V2 Agent Package | Harness 场景包字段向 AgentDefinition 对齐 |

---

## 2. 用户问题

### 2.1 当前痛点

1. **搭建演示场景成本高**：做一个新的行业 demo，需要同时写 mock 接口、工作流/agent 配置、prompt、测试用例，能力分散在不同模块。
2. **高码入口不清晰**：当前只有内部代码骨架（`backend/app/core/agent/agents/`），没有面向开发者的高码 SDK 或标准包。
3. **场景不可复用**：每个客户的演示代码各自维护，无法沉淀为可共享的行业模板。
4. **缺少自动化验证**：演示靠人工点，无法批量回归验证 agent 在多个场景下的行为。
5. **与生产链路脱节**：今天的演示配置很难平滑升级为可发布的 Agent Package。

### 2.2 Harness 解决的问题

- 交付团队可以用一个场景包 + 一个命令跑通完整演示。
- 高级用户/合作方可以用代码方式定义、版本管理和测试智能体。
- 演示模板可以跨项目复用，沉淀行业最佳实践。
- 每个场景都有自动化 smoke/eval，演示前可快速验证。
- 演示场景自然演进为 V2 的正式高码智能体包。

---

## 3. 目标用户

| 用户 | 需求 |
| :--- | :--- |
| 千智内部交付/售前 | 快速搭建行业演示场景，降低 demo 准备成本 |
| 千智内部开发者 | 用标准方式维护系统内置/行业子智能体 |
| 高级用户 / 合作方开发者 | 把专业提示词、工具组合、测试用例纳入代码版本管理 |
| 企业管理员 | 审核智能体权限、来源、版本和运行范围 |

---

## 4. 设计原则

1. **一层而非一套**：Harness 是 Runtime 之上的组装层，不新造 runtime。
2. **场景即包**：一个演示场景就是一个自包含的 Agent Package 雏形。
3. **mock 即业务系统**：mock-server 作为外部业务系统的替身，agent 通过标准 backend 调用。
4. **可见性 ≠ 权限**：模型能看到工具，但执行时仍受权限和审批控制。
5. **演示到生产可演进**：今天的场景包字段直接对齐 V2 AgentDefinition。
6. **SaaS 形态优先**：保持 HTTP + SSE + 状态落库，不学本地 CLI 长活进程。

---

## 5. 核心能力

### 5.1 `create_agent()` 一键创建

提供一个类似 DeepAgents 的函数入口：

```python
from qianzhi.agent import create_agent
from qianzhi.agent.backends import MockBackend

agent = create_agent(
    model="default-llm",
    backend=MockBackend(scenario="nbyh_whxjfz"),
    system_prompt="你是外汇交易助手...",
    subagents=[{"name": "risk-reviewer", ...}],
)
```

### 5.2 场景包标准

每个场景包包含：

```text
scenario-name/
├── agent.yaml          # Agent 定义
├── prompts/            # 系统提示词
├── skills/             # 可选 Skill
├── memory/             # 可选记忆文件
├── evals/              # 评测用例
├── demo.yaml           # 演示脚本
└── README.md
```

### 5.3 Mock 服务深度集成

- 通过 `MockBackend` 自动把 mock-server 路由转换为 agent 工具
- 场景切换通过 `X-Mock-Scenario` 自动完成
- 演示复位一键调用 mock reset endpoint

### 5.4 子智能体声明式定义

支持在 `agent.yaml` 中声明子智能体：

```yaml
subagents:
  - name: risk-reviewer
    description: 审查风控规则和高风险客户
    prompt: prompts/risk-reviewer.md
    max_steps: 5
```

### 5.5 自动化评测

每个场景包支持 `evals/*.yaml`：

```yaml
- name: 大额交易需复核
  user: 客户要买入 2000 万美元即期
  assert:
    - tool_called: forex_risk_check
    - response_contains: 需要复核
```

### 5.6 Profile 与模型适配

针对不同模型/供应商提供 harness profile：

- 默认 profile
- OpenAI / Anthropic / DeepSeek / 本地模型适配
- 工具描述重写、 excluded tools、prompt 后缀

---

## 6. 用户故事

### 6.1 交付团队搭建新 demo

> 作为交付工程师，我想在一小时内搭建一个“CRM 客户管理”智能体演示，
> 这样我可以在客户现场展示 agent 与业务系统的真实交互。

验收：

- 复制 `agent-scenarios/forex-assistant/` 模板
- 替换 mock 场景为 `crm-demo`
- 修改 `agent.yaml` 和 `prompts/system.md`
- 运行 `python scripts/run-scenario.py agent-scenarios/crm-assistant` 通过

### 6.2 高级用户代码化定义智能体

> 作为高级用户，我想用代码/配置文件定义智能体，并纳入 Git 版本管理，
> 而不是只能在 UI 里用自然语言生成。

验收：

- 可以提交 `agent.yaml` + `prompts/` + `evals/` 到仓库
- 可以通过 CLI 本地测试：`qianzhi agent test`
- 可以推送为工作区草稿：`qianzhi agent push`

### 6.3 演示中心一键运行

> 作为售前，我想在演示中心选择一个行业模板，一键初始化数据并运行演示。

验收：

- 演示中心列出所有已注册场景包
- 点击“运行演示”自动复位 mock、执行 demo.yaml、展示结果

### 6.4 自动化回归验证

> 作为 QA，我想在每次发版前自动跑一遍所有演示场景的 eval，
> 确保 agent 行为没有退化。

验收：

- CI 可以运行 `qianzhi agent eval agent-scenarios/`
- 输出机器可读的报告和退出码

---

## 7. 产品边界

### 7.1 V1 验证期已做（内部预览，不进入 V1 产品验收）

- `create_agent()` 基础入口
- `MockBackend` 和 mock 场景集成
- 场景包目录结构和 `agent.yaml` 基础 schema
- `demo.yaml` 自动运行
- 1 个外汇示例场景
- 内部开发者可用的 `scripts/run-scenario.py`

### 7.2 V2 阶段做

- 完整 middleware 生态（skills、memory、permissions、summarization、trace）
- `WorkspaceBackend`、`FilesystemBackend`、`SandboxBackend`
- `evals/*.yaml` 自动化评测
- CLI/SDK：`qianzhi agent init/test/push/diff/rollback`
- 与 V2 AgentDefinition 完全对齐
- 演示中心 UI 集成
- 版本、签名、供应链治理
- CRM、OA 等新增示例场景

### 7.3 不做

- 不替换现有 `AgentRuntime`
- 不引入 LangGraph 作为依赖
- 不做本地 CLI 长活进程形态
- 不默认开放子智能体递归
- 不在 V1 阶段承诺公共智能体市场

---

## 8. 成功指标

| 指标 | 目标 |
| :--- | :--- |
| 搭建新演示场景时间 | 从 1-2 天降到 1 小时内 |
| 场景包复用率 | 至少 3 个内部项目复用同一模板 |
| 演示前自动化验证覆盖率 | 100% 核心场景有 smoke eval |
| 高码场景升级率 | V1 演示场景 80% 可平滑升级为 V2 Agent Package |
| 内部开发者满意度 | 调研得分 ≥ 4/5 |

---

## 9. 竞品对标

| 能力 | DeepAgents | OpenAI Agents SDK | 千智 Harness 目标 |
| :--- | :--- | :--- | :--- |
| 创建入口 | `create_deep_agent()` | `Agent(...)` + `Runner.run()` | `create_agent()` |
| 运行形态 | 本地/CLI 长活 | SDK / 服务端 | SaaS HTTP + SSE |
| Middleware | 丰富（filesystem、subagents、skills、memory、permissions） | hooks | 分阶段对齐：mock、subagents、skills、permissions、trace |
| Backend | StateBackend、FilesystemBackend、SandboxBackend、StoreBackend | 无 | MockBackend、WorkspaceBackend、FilesystemBackend、SandboxBackend |
| 子智能体 | `task` 工具委派 | handoff / agent-as-tool | 声明式 `subagents` + `task` 工具 |
| 评测 | RubricMiddleware + evals | 较薄 | `evals/*.yaml` + rubric middleware |
| 与平台集成 | 弱（本地优先） | 弱 | 强（mock、工作区、skill runner） |

---

## 10. 实现路线图

### Phase 1：Harness 骨架与 mock 演示（V1 验证期，2-3 周）

- 搭建 `backend/app/core/agent/harness/` 目录
- 实现 `create_agent()`、`AgentMiddleware` 协议、`BackendProtocol`
- 实现 `MockBackend` 和 mock 路由自动转工具
- 实现 `ScenarioLoader` / `ScenarioRunner` 基础版
- 重写 `nbyh_whxjfz` 为场景包 `agent-scenarios/forex-assistant/`
- 提供 `scripts/run-scenario.py`

### Phase 2：完整 middleware 与多场景（V2，3-4 周）

- 补齐 `SkillsMiddleware`、`MemoryMiddleware`、`SummarizationMiddleware`
- 补齐 `PermissionsMiddleware`、`HumanInTheLoopMiddleware`、`TraceMiddleware`
- 实现 `WorkspaceBackend`、`FilesystemBackend`
- 新增 CRM、OA 演示场景
- 支持 `demo.yaml` 完整断言

### Phase 3：V2 Agent Package 与 CLI（V2-A/B，1-2 个月）

- `agent.yaml` schema 与 V2 `AgentDefinition` 对齐
- 提供 CLI：`qianzhi agent init/test/push/diff`
- 演示中心 UI 集成
- 版本、回滚、Git 同步

### Phase 4：生产治理（V2-C/D，2-3 个月）

- 签名、供应链审计
- 多环境发布
- 沙箱代码扩展
- 企业权限与审批治理

---

## 11. 风险与依赖

| 风险/依赖 | 说明 | 缓解措施 |
| :--- | :--- | :--- |
| AgentRuntime hook 改造 | 需要在 runtime 中增加 middleware 调用点 | 与 Runtime 负责人对齐；保持向后兼容 |
| mock-server 未进 docker-compose | 当前 compose 里没有 mock-server | V1 演示前补进 compose |
| V2 AgentDefinition 设计变更 | 场景包字段可能与 V2 设计冲突 | 字段直接向 V2 PRD 对齐；预留迁移器 |
| 子智能体递归门禁 | Harness 不能破坏 V1 子智能体不递归的不变量 | 默认栈中子智能体不再注入子智能体 schema |
| 工具权限边界 | 自动生成工具时要防止权限扩大 | permissions 默认空，需要显式声明；写操作默认 interrupt |

---

## 12. 文档维护规则

- 新增 middleware/backend 时同步更新技术方案 `AGENT_HARNESS_ARCHITECTURE.md`
- 新增场景包能力时同步更新本产品 PRD
- 与 `MOCK_DEMO_CENTER.md`、`09-agent-code-development.md` 保持字段一致
- 完成度统一进入 `doc/progress/PROJECT_STATUS.md`

---

## 13. 验收场景

| 场景 | 期望结果 |
| :--- | :--- |
| 一键创建 agent | `create_agent(backend=MockBackend("nbyh_whxjfz"))` 返回可运行 AgentRuntime |
| 运行场景演示 | `python scripts/run-scenario.py agent-scenarios/forex-assistant` 输出 pass |
| 新增场景 | 复制模板后修改 mock/agent/demo，无需改动 harness 代码即可跑通 |
| 子智能体委派 | agent.yaml 声明 subagent 后，主 agent 可自动委派 |
| 自动化评测 | V2：evals/*.yaml 可在 CI 中运行并输出报告 |
| V2 对齐 | V1 场景包字段可无冲突映射到 V2 AgentDefinition |
