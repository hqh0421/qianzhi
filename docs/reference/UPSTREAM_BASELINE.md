# LangChain 系列本地上游基线

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 更新：2026-09-03｜来源：上游默认分支及独立锁定发行包｜用途：架构阅读与可执行差分基线。

| 项目 | 本地目录 | 分支 | 当前包版本 | commit（提交日期 2026-09-02） |
| --- | --- | --- | --- | --- |
| LangChain | `reference-projects/langchain-ai_langchain` | master | 1.3.18 | `f5ee2b65f4cf2f1a9fe688bcae6ad2af966582bd` |
| LangGraph | `reference-projects/langchain-ai_langgraph` | main | 1.2.11 | `11738d83db4320bb191804342b5c76ae7eca54a0` |
| Deep Agents | `reference-projects/langchain-ai_deepagents` | main | 0.7.13 | `54fe91fd3745e285899961bfe74380c837674164` |

三个工作树无本地修改，HEAD 与本次更新的 origin 对应分支均为 `0 0`（无领先/落后）。使用 fetch 与 fast-forward 更新，没有强制覆盖或重新克隆。仓库原为 shallow/partial clone，完整历史未承诺下载；LangChain 保留 sparse checkout 并补齐现代 Agent 源码 `libs/langchain_v1`。

## 源码入口与版本读取

- 现代 LangChain：`libs/langchain_v1/pyproject.toml`；middleware 在 `libs/langchain_v1/langchain/agents/middleware/`。
- `libs/langchain/pyproject.toml` 的包名为 **langchain-classic**，其 1.0.8 版本不能用来判断现代 LangChain 是否过旧。
- LangGraph：`libs/langgraph/pyproject.toml`。
- Deep Agents：`libs/deepagents/pyproject.toml`。

本次发现并纠正了最初将 langchain-classic 当作现代 LangChain 的目录误读。Deep Agents 0.7.13 声明 `langchain>=1.3.18,<2.0.0`；现代 LangChain 1.3.18 声明 `langgraph>=1.2.11,<1.3.0`。完整传递依赖已在 Python 3.12.13 独立环境 lock、安装并运行首批八项上游行为。应用后端另外完成 LangChain/LangGraph 可选依赖共存、安装和原生高码集成测试；Deep Agents 尚未安装到应用后端。

这里的“最新”指本次联网抓取时的默认分支，不等于选择所有预发布 tag。差分测试使用 PyPI 固定发行包与制品哈希，不使用浮动 master/main；参考源码与 wheel 仅确认包版本相同，尚未宣称内容完全相同。

## 可执行发行包基线

- 环境：`backend/evals/upstream_alignment/.venv`；完整依赖与来源：同目录 `uv.lock`，已允许纳入版本控制。
- 核心实装版本：langchain 1.3.18、langchain-core 1.6.1、langgraph 1.2.11、langgraph-checkpoint 4.2.0、deepagents 0.7.13、pydantic 2.13.5。
- 报告验证全部已安装上游包版本与 lock 一致，并记录输入、脚本及千智 Agent 源码 SHA-256。
- 八项首批行为：五项与千智一致，三项千智未支持；真实图执行、内存检查点与虚拟文件 backend，不涉及真实模型或生产故障恢复。
- [复现说明](../../backend/evals/upstream_alignment/README.md)与[机器报告](../../backend/evals/upstream_alignment/latest-report.json)。

## 更新前提交（保留追溯）

- LangChain：`82fd04260c15a232af0bc9f4983413f0e63fef64`。
- LangGraph：`644815f9e5bc52ad8f7a5227a456227e9c3e639b`。
- Deep Agents：`59ae459691e67af65ed5dd299817781b6ee36152`。

实施程度与后续基线验证见[长期对齐进度](../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md)。
