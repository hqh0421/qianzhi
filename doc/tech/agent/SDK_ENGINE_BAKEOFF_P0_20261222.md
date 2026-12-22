# Agent Engine SDK / Harness P0 — 2026-12-22 行为对照实测

**结论：不更换当前自研 native 运行内核。** 只证明本轮离线合成行为，不能宣布追平所有上游能力。基线千智 v3 `a1d7834b6d8155da25b4e600aefda7be4b61da14`，当前 worktree 生产代码未改动。

## 实测（H，本机现有两个 venv，零真实 token）

| 行为 | LangChain/LangGraph/Deep Agents | Native |
|---|---|---|
| 纯文本、单工具、多工具、上下文注入、审批挂起恢复、模型短路、可寻址 checkpoint 历史 | 7/7 | 7/7 一致 |
| Deep Agents 虚拟 StateBackend 文件写后读 | 通过 | unsupported（未接入该 backend） |
| 模型在已完成工具后故障，重新调度不重复工具 | 通过（内存 checkpoint，合成故障） | 通过（原 native_safety 回归） |
| 无工具轮文本流：收敛→完成、最终聚合一致 | 通过 | 通过 |
| native 安全回归 | 无同组上游对照 | 10/10（租户、用户、审批键漂移、并发恢复、预算、模型故障重试、取消） |
| native 流式模块 | 仅上述无工具轮同口径 | 6/6（含工具轮、reasoning 隔离、provider fake） |
| AgentScope | 未运行；既有两套 venv 无 agentscope | 不比较 |

主版本 LangChain 1.3.18、LangGraph 1.2.11、Deep Agents 0.7.13 与当前 lock 固定值一致；**传递版本不一致**（35 项，如 langchain-core 1.6.1→1.8.1、pydantic 2.13.5→2.14.3），还缺锁定依赖（如 pydantic-settings）。因此只是当前源码 + 既有安装环境的复验，不是完全冻结依赖的验收。完整冻结依赖与 AgentScope 未确认可离线安装，不联网、不拉镜像、不修改已有 venv。

## 可复现入口

独立小脚本 `backend/evals/upstream_alignment/bakeoff_p0.py` 以显式传入的两个 Python 路径运行现存用例，再跑上游故障重试和无工具流、native 安全/流式测试。仅 stdout JSON；保留逐例结果、期望、锁版本差异、源码 sha256。当前严格返回非零（unsupported/未运行/环境漂移），不能用脚本退出 0 误报 parity。示例（H 仓库根目录，无需启动服务）：

~~~powershell
$p = "D:/AI/Qianzhi/backend/.venv/Scripts/python.exe"
& $p -B backend/evals/upstream_alignment/bakeoff_p0.py --native-python $p --upstream-python "D:/AI/Qianzhi/backend/evals/upstream_alignment/.venv/Scripts/python.exe"
~~~

子进程清理凭据环境、关闭 tracing、启用 Python socket 审计拦截（Windows asyncio 自管 socketpair 除外），模型和工具全是合成实现。不是 OS 沙箱证明；真实网络、真实模型、数据库、生产服务均未使用。

## 未完成 / 开源组件采用门禁

1. 在隔离、固定版本环境 `uv sync --frozen --offline` 暂不可确认全部依赖缓存；待完整离线制品可用，再生成冻结对照报告，采用前必须确认依赖许可与实际版本。
2. AgentScope 固定版本 + 同一合成适配器（工具、上下文、审批、故障/恢复、流）；未完成前不得计为 pass。不要求复制厂商专属虚拟文件 API，但必须对同等业务能力具备可验收语义。
3. 真实 PostgreSQL checkpoint/幂等、进程崩溃、重试与审批绑定、真并行隔离、跨租户攻击、预算账本压测另立证据；用户界面的 SSE、掉线恢复及模型质量亦未验收。
4. SDK 公共契约相对引擎独立。只有在同合同、同预算、同保护边界、同异常集下，外部实现的可靠性/成本显著改善，且迁移成本、许可证与长期维护满足企业需求，才替换内部实现；否则优先复用不改变语义的成熟组件。
