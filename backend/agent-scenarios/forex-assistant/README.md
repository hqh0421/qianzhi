# 外汇询价助手场景包

基于 mock-server 的 `nbyh_whxjfz` 场景，演示 Agent Harness 如何快速搭建一个高码外汇交易助手。

## 运行方式

```bash
# 1. 启动 mock-server
cd mock-server
pnpm install
pnpm dev

# 2. 运行场景演示（从 backend 目录，使用 backend 虚拟环境）
cd backend
uv run python ../scripts/run-scenario.py ../agent-scenarios/forex-assistant
```

## 场景包结构

```text
agent-scenarios/forex-assistant/
├── agent.yaml          # Agent 定义与 backend 配置
├── prompts/system.md   # 系统提示词
├── mock-routes.yaml    # mock-server 路由到工具映射
├── demo.yaml           # 演示脚本与断言
└── README.md
```

## 关键能力

- `create_agent(backend=MockBackend("nbyh_whxjfz"))` 自动获得 13 个业务工具。
- 通过 `demo.yaml` 自动化运行并断言工具调用。
- `risk-reviewer` 子智能体作为风控审查示例。
