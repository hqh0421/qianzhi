# LangChain 系列行为差分基线

真实 PostgreSQL 门禁单独运行 `test_postgres_persistence.py`，使用后端的 langchain extra 和宿主 PostgreSQL 服务器；不会在独立上游环境里伪造数据库。门禁默认在与开发库隔离的专用数据库 `qianzhi_alignment` 运行（默认派生连接首次自动创建；`QIANZHI_ALIGNMENT_POSTGRES_DSN` 覆盖时不创建），避免开发流量的运行长事务阻塞上游 `CREATE INDEX CONCURRENTLY`。十八项连接/跨进程/提交窗口/竞争/核对/事务边界/平台工具事务、持久 admission ticket 及 lease handoff 检查的范围、安装和清理规则见[持久执行方案](../../../doc/tech/agent/LANGGRAPH_POSTGRES_PERSISTENCE.md)，结果见 postgres-report.json。它与下文八项模型行为差分分别报告。

此目录是独立验证环境，不改变后端应用的依赖。PyPI 发行包固定为 LangChain 1.3.18、LangGraph 1.2.11、Deep Agents 0.7.13；完整依赖、下载源与制品哈希由 `uv.lock` 固定。它们与参考源码中的包版本相同，但不假定 wheel 内容等于默认分支 commit。

## 复现

在仓库根目录安装（首次需要网络，之后复用缓存）：

```powershell
uv sync --frozen --project backend/evals/langchain_alignment --python backend/.venv/Scripts/python.exe
```

工作目录切换至 `backend` 后：

```powershell
# 严格差分：任何不一致、未支持、基线错误都会返回退出码 1。
.venv/Scripts/python.exe evals/langchain_alignment/compare.py
.venv/Scripts/python.exe evals/langchain_alignment/compare.py --engine native

# 当前阶段回归：要求上游全部满足固定预期，千智恰好剩下三个已登记缺口。
.venv/Scripts/python.exe -m pytest evals/langchain_alignment/test_alignment.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m pytest evals/langchain_alignment/test_native.py -q -p no:cacheprovider
```

容量基准使用显式 DSN，不读取或输出凭据。默认固定负载为 2 个容量槽、每轮 8 个并发尝试、5 轮、每个已准入租约持有 300ms、最多等待 200ms：

```powershell
.venv/Scripts/python.exe -m evals.benchmark_agent_capacity `
  --dsn $env:QIANZHI_ALIGNMENT_POSTGRES_DSN `
  --output-path evals/langchain_alignment/capacity-benchmark-report.json
```

报告记录准入/拒绝等待、完成吞吐、峰值活动租约、`pg_stat_activity` 连接占用、环境与源码哈希，并删除随机测试 schema。结构门禁只验证容量和记账不变量，不用单台开发机的延迟作为生产阈值。

阶段回归通过不代表差分全通过。新缺口、异常、基线变化都会失败；已登记缺口被修复时也会失败，要求人工核对证据并更新门禁。`latest-report.json` 分开保存默认链和原生高码路径的八项结果、环境版本、完整已安装上游版本与 lock 核验、测试输入/适配脚本/千智 Agent 源码摘要。报告是本次工作树的证据，修改代码后必须重新生成。

## 已测范围与限制

`common.py` 给双方提供相同的消息驱动模型脚本；工具返回相同输入。上游实际运行 LangChain/LangGraph 编译图和 Deep Agents StateBackend；千智实际运行 Harness/AgentRuntime，仅模型与宿主存储服务是替身。两个 Python 子进程隔离依赖，并关闭 LangSmith tracing；不调用真实模型。

| 固定用例 | 本次结果 |
| --- | --- |
| 纯文本响应 | 一致 |
| 单工具调用、结果与消息配对 | 一致 |
| 多工具调用、参数和次数 | 一致；独立工具执行先后不作承诺 |
| 模型上下文注入 | 一致；不代表节点状态更新等效 |
| 审批暂停并恢复原调用 | 一致；双方均内存状态，无真实持久性结论 |
| 模型 wrap 短路 | 上游执行通过；千智协议尚未支持，显式登记 |
| 检查点历史 | 上游内存检查点执行通过；千智尚无对应 API |
| Deep Agents 文件写后读 | 上游虚拟 StateBackend 执行通过；千智尚无兼容 backend |

`unsupported` 是从现有 API 核查登记的缺口，不伪造成功调用。模型/工具调用次数、确切参数、答案和 tool-call 配对参与比较；token 数、延迟、流式事件、多模态、审批编辑/拒绝/竞争、真实数据库、跨进程恢复、租户安全和任务质量尚不在本批用例中。内存虚拟文件不等于操作系统沙箱。

当前结果为 **5 aligned / 3 unsupported / 0 different / 0 error / 0 baseline_error**。这只是八项起始用例，不能换算为整个三层架构的实施比例。长期矩阵见 [对齐进度](../../../doc/progress/AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)。

新增 `native.py` 实际调用应用代码的 `create_langgraph_agent()`，同一八项结果为 **7 aligned / 1 unsupported**，仅 Deep Agents backend 尚未接入。它复用真实 LangChain/LangGraph 执行器，通过千智工具适配与审批入口；新增 `native_safety.py` 十组权限/故障边界检查。二者通过 `test_native.py` 门禁，原始结果分别存于 native-report.json 与 native-safety-report.json。两条执行路径不混合计数，详细实现与限制见[原生适配方案](../../../doc/tech/agent/LANGGRAPH_NATIVE_ADAPTER.md)。
