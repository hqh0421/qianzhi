# Durable 跨版本审批恢复门禁

## 范围与结论

2026-12-24，Python Native Harness 旧版 `v3.0.2`（`4b94185efc10bb2f3b218e3ff2f74617acb8afc6`）与新版本 `ade87337ea7e2587415056c78fc78a0c9f37babe` 在同一个一次性 PostgreSQL 16.15 数据库、不同 Python 进程中运行，模型为固定 mock，外部业务权威为独立事务的合成 UPS 报价账本。实际入口是 `create_native_agent().run()`、`resume_public()`、`uncertain_tools()`、`reconcile_tool()`、`retry()`，而不是另造执行引擎或只检查回答文本。运行时宿主 definition 和 revision 保持兼容；实测版本源码分别挂载并验证导入路径。旧版和新版快照 schema 都是 2，这是同 schema 跨 Git 发布的恢复证明，不是任意 schema 的自动迁移承诺。

| 场景 | 观测及验收标准 |
| --- | --- |
| 未变更审批 | 旧版挂起时 0 业务写入；新版批准后仅 1 决策效果及 1 回执、初始模型只调用 1 次、最终模型 1 次；重复审批拒绝且无新增写入 |
| 报价发生变更 | 同事务检查当前证据摘要，旧审批不能定标，0 回执 |
| 用户权限撤回 | 权威端即时权限检查拒绝，0 回执 |
| 已提交后进程中断 | 业务事务提交后在 Host 返回前硬退出；ledger 标记 unknown/uncertain，未核对前不重写；按原 operation ID 查原回执并由认证 Host 提交证据对账，继续执行得到原回执；总数 1 写入、1 回执、2 模型调用 |
| 无可见回执 | 读取不到已有回执，不推断无效果、不再次写入；仍标记 uncertain / 待人工核对 |
| 宿主 revision 不兼容 | 明确 PermissionError 阻止恢复，无模型或业务写入 |
| 快照 schema 不兼容 | 明确 ValueError（新 schema 超出可读版本），无模型或业务写入 |

## 安全和适用边界

- 本门禁验证现有 PostgreSQL checkpoint、approval、tool ledger 和受信 Host 对账机制协作；不修改生产执行逻辑、不新增调度器，也不声称任意外部 HTTP 操作 exactly-once。
- 报价与权限变更由合成下游的同一事务实现，原 operation ID 由预先确认的工具参数携带。**不是千智云真实联调，也不证明通用业务 RBAC 或实际 UPS 定标已上线。** 每个外部业务系统仍必须提供当前权限/证据核查和权威回执查询。
- 未知回执由门禁中受信模拟 Host 判定待核对；不是新增线上自动对账功能。中断后原始待审批状态与 uncertain ledger 能阻止不明写入，但可能重新挂起、需要用户再次授权通过安全门；本次不承诺无需再次人工确认。
- 不触碰生产数据、模型密钥、业务容器和真实供应商，不发生真实定标。一次性 DB 和随机 schema 专用，必须使用显式测试 DSN；不要传业务数据库 DSN。
- 两个源码版本使用同一现有容器依赖环境，未验证不同依赖镜像、不同 PG schema 迁移或跨宿主滚动发布的自动调度/路由。

## 复现

在两个干净 checkout 中分别检出旧版和准备验收的新版本。在一次性 PostgreSQL 中，使用明确的测试 DSN（环境变量 `QIANZHI_DURABLE_TEST_DSN`），指定 Python 环境中已安装的后端依赖；脚本无需 pytest 或线上模型。测试通过时打印 7 个 PASS 项，退出码 0；失败返回非零。重复运行会生成独立随机 schema。

PowerShell / Docker Desktop 示例（以下变量中的路径必须指向独立的旧/新 backend 目录，镜像需已存在）：

~~~powershell
$OldBackend = (Resolve-Path 'D:/AI/Qianzhi-durable-old-20261224/backend').Path
$NewBackend = (Resolve-Path 'D:/AI/Qianzhi-durable-20261224/backend').Path
$Suffix = [guid]::NewGuid().ToString('N').Substring(0, 12)
$Net = "qz-durable-$Suffix"
$Pg = "qz-durable-pg-$Suffix"
$Run = "qz-durable-run-$Suffix"

docker network create --internal $Net
try {
    docker run -d --name $Pg --network $Net --cpus 0.5 --memory 384m `
      -e POSTGRES_PASSWORD=synthetic-test-only -e POSTGRES_DB=durabletest postgres:16-alpine
    if ($LASTEXITCODE -ne 0) { throw 'Disposable PostgreSQL startup failed' }
    for ($i = 0; $i -lt 30; $i++) {
        docker exec $Pg pg_isready -U postgres -d durabletest
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 1
    }
    docker run --rm --name $Run --network $Net --cpus 0.75 --memory 768m `
      --mount "type=bind,source=$OldBackend,target=/old,readonly" `
      --mount "type=bind,source=$NewBackend,target=/new,readonly" `
      -e "QIANZHI_DURABLE_TEST_DSN=postgresql://postgres:synthetic-test-only@${Pg}/durabletest" `
      -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python qianzhi-backend:v3.0 `
      /new/evals/upstream_alignment/durable_cross_release.py /old /new
    if ($LASTEXITCODE -ne 0) { throw 'Cross-release test failed' }
}
finally {
    docker rm -f $Pg
    docker network rm $Net
}
~~~

此次使用的本地镜像 ID：`qianzhi-backend:v3.0` 为 `sha256:d813c2d566b61d4d82b71ca6b0497fbf3136e9b5791a07e5e0cd9a715d93fd08`，`postgres:16-alpine` 为 `sha256:721873c34ceb9f8d8fc265984940dc982404c105f19ad51be9fdc5970a6080ea`。测试资源限制：执行容器 0.75 CPU / 768 MiB，数据库 0.5 CPU / 384 MiB。无外网访问。

原生机制在此测试范围够用，当前不引进 DBOS/Temporal 或迁移引擎；如实际业务集成或跨主机故障恢复成本出现证据再比较。
