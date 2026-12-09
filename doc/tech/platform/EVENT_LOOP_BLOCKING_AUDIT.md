# 事件循环同步阻塞审计与修复排期

> 文档版本 1.0｜状态：审计结论 + 修复排期（v3.0.1 patch 批次）｜审计日期 2026-12-09｜审计范围：backend/app 全量（四类模式：事件循环冻结 / GIL 占用 / 无界等待 / 锁热点）｜上级入口：[技术栈边界决策](STACK_BOUNDARY_DECISION.md)

## 决策口径

事件循环内**禁止同步重操作**：协程模型下即使 OpenSSL 层释放 GIL，单线程事件循环本身在同步调用期间无法切换协程——所有并发请求一起冻结。修复基准 = 重操作一律 `asyncio.to_thread`（仓内正确先例：`cached_embedding.py`、`knowledge.py` 下载路径）或原生 async 客户端。

## A 类：事件循环冻结（实锤）

| # | 严重度 | 位置 | 问题 | 修复 |
| :--- | :--- | :--- | :--- | :--- |
| A1 | 高 | `knowledge_service.py:894` | `ExtractProcessor.extract()`（PDF 解析，paddle/mineru）同步跑在 async 方法；mineru 内部含 `time.sleep` 轮询——大文件解析期间**全实例冻结**（秒~分钟级） | `asyncio.to_thread` 包裹（P1） |
| A2 | 高·低频 | `workflow.py autolayout 路由 → autolayout.py:78` | 同步 `subprocess.run(["node",...], timeout=30)`——点击自动布局**全实例冻结 ≤30s** | `asyncio.create_subprocess_exec` + `wait_for`（P2） |
| A3 | 中 | `identity_service.py:278/285` | 登录路径 `hashlib.scrypt(n=2**14)` 同步调用——单次 ~100ms CPU；事件循环单线程下**每次登录卡循环 ~100ms**，并发登录排队放大 | to_thread 包裹（P3；OpenSSL 释放 GIL 后线程池并行才产生收益） |
| A4 | 中 | `object_storage_service.py`（minio SDK = urllib3 同步客户端） | knowledge.py 下载路径已 to_thread ✓；**file.py 上传路径待核验**，未包裹处网络往返期间冻结循环 | 逐调用点核验补齐（P4） |
| A5 | 低 | `mineru_pdf_extractor.py:174/180/200`、`ocr_engine.py:118` | `time.sleep` 轮询——随 A1 进线程自动解除 | 随 P1 |

## B 类：无界等待（协程挂起不返回）

| # | 严重度 | 位置 | 问题 | 修复 |
| :--- | :--- | :--- | :--- | :--- |
| B1 | 中 | `agent_native_runtime_resources.py:36` | `asyncio.Lock` 持锁跨 `persistence.open()`（PG 连接**无超时**）——2026-12-09 实测：DB 隧道异常时 uvicorn 启动挂 ~10 分钟 | open 加 connect_timeout + 有界重试；把"无限挂起"变"有界失败"（P5） |

## C 类：确认无风险（勿误伤）

- 触发执行器 `execute_claimed_run`：执行期零连接占用（会话短开短关，心跳/watcher 独立任务）
- SSE（workflow_stream / agent chat stream）：producer task + queue + 取消清理
- 对话锁（conversation_lock_service）：try-acquire 快败 + 释放清理字典
- graph_runtime 线程锁表：WeakValueDictionary 无泄漏
- LLM 调用：httpx 四段超时（connect/read/write/pool）齐全

## 修复排期（v3.0.1 patch 批次——不改 AC 的修补，演练 patch 位纪律）

| 批次 | 内容 | 预估 |
| :--- | :--- | :--- |
| P1 | A1+A5：提取链 to_thread 包裹 | 0.5d |
| P2 | A2：autolayout 异步子进程 | 0.5d |
| P3 | A3：scrypt to_thread | 0.5d |
| P4 | A4：file.py 上传路径核验补齐 | 0.5d |
| P5 | B1：persistence open 超时+有界重试 | 0.5d |
| P6 | 守卫：ci-gate 第五道——静态扫描 `async def` 体内 sync 重操作（time.sleep/subprocess.run/requests.）黑名单，防回潮 | 0.5d |

合计约 3 人日；修复以 `v3.0.1` patch tag 发布（ci-gate 全量照跑）。
