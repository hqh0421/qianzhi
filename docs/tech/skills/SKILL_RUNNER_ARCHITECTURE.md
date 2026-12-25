# Skill Runner 执行与产物存储方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-07-31

## 1. 目标

`qianzhi-skill-runner` 是独立于 API、Worker 和 Dify Code Sandbox 的 Skill 执行容器。它负责运行工作区 Skill 包中的受支持脚本，并把执行结果交回后端；后端负责鉴权、工作区校验、MinIO 读写和审计。

本方案解决以下问题：

- Skill 不再局限于 Markdown 提示词，可以携带脚本、模板和附件。
- Skill 包和执行产物均按工作区隔离存储。
- 用户脚本不在 `qianzhi-backend` 或 Celery Worker 进程中执行。
- 用户脚本不接触数据库、MinIO 或后端的长期凭据。
- 文档、表格、PDF、图片等产物具有统一的对象路径和元数据。

## 2. 组件边界

```text
Agent / API
  -> qianzhi-backend
       1. 鉴权并校验 workspaceId/skillId
       2. 从 MinIO 下载 Skill ZIP 并校验 SHA-256
       3. 调用 qianzhi-skill-runner 内网 API
       4. 校验 runner 返回的产物
       5. 注册为 WorkspaceFile 并返回鉴权下载信息
  -> qianzhi-skill-runner
       1. 校验内部调用令牌和请求限制
       2. 安全解压 Skill ZIP
       3. 创建一次性 inputs/outputs 工作目录
       4. 以受限子进程运行声明的入口脚本
       5. 扫描 outputs/ 并返回产物
       6. 清理本次执行目录
```

现有 `qianzhi-sandbox` 继续服务工作流 Code 节点，不承担完整 Skill 包执行。两类运行时的输入、依赖、生命周期和安全策略不同，不合并成一个服务。

## 3. Skill 包执行声明

可执行 Skill 必须在 `SKILL.md` YAML frontmatter 中声明：

```yaml
---
name: report-generator
description: 根据结构化数据生成 Word 报告
version: 1.0.0
execution:
  runtime: python
  entrypoint: scripts/main.py
  timeoutSeconds: 60
---
```

第一阶段只支持：

- `runtime: python`
- 包内相对路径入口，扩展名必须为 `.py`
- 最大执行时间由平台配置限制，Skill 声明只能缩短，不能突破平台上限
- 不支持运行时安装依赖、Shell 入口和任意系统命令声明

没有 `execution` 声明的 Skill 是提示词/知识型 Skill，只能通过 `load_user_skill` 加载。

## 4. 运行目录契约

runner 为每次执行创建一次性目录：

```text
/tmp/qianzhi-skill-runs/{runId}/
  package/              # 解压后的 Skill 包
  inputs/input.json     # Agent 传入的 JSON 参数
  outputs/              # 唯一允许回传的产物目录
```

入口脚本获得以下环境变量：

| 变量 | 说明 |
| :--- | :--- |
| `QIANZHI_SKILL_RUN_ID` | 本次执行 ID |
| `QIANZHI_SKILL_INPUT` | `input.json` 的绝对路径 |
| `QIANZHI_SKILL_OUTPUT_DIR` | 产物输出目录 |

脚本标准输出用于简短执行日志，业务文件必须写入 `QIANZHI_SKILL_OUTPUT_DIR`。

## 5. MinIO 对象布局

Skill 包沿用：

```text
workspace/{workspaceId}/skills/{skillId}/{contentHash}_{skillName}.zip
```

执行产物注册为工作区文件，沿用统一文件对象布局：

```text
workspace/{workspaceId}/files/{fileId}_{filename}
```

`WorkspaceFile.metadata` 保存 `runId`、`skillId`、`skillName`、包内产物路径和
SHA-256。工具结果返回 `fileId`、`name`、`mimeType`、`size` 和后端鉴权下载路径；
全局主 Agent 对话从工具结果渲染文件卡片，浏览器下载统一经过
`/api/v1/files/workspace/{fileId}/download`，不暴露 MinIO 地址。runner 不持有 MinIO
密钥；第一阶段产物通过受限响应返回后，由后端写入 MinIO。后续大文件模式可以改为
后端签发限定对象路径、大小和有效期的一次性上传票据。

## 6. 已实现的安全控制

当前第一阶段已经实现：

- 内部 Bearer Token，拒绝匿名调用。
- ZIP 文件数、压缩后大小、解压后总大小限制。
- 拒绝绝对路径、`..`、反斜杠、符号链接和特殊文件。
- 入口必须位于包目录内，并且只能是受支持的运行时文件。
- 子进程清空敏感环境，只传递最少运行变量。
- 限制超时、内存、CPU 时间、文件大小、进程数、stdout/stderr 大小。
- 只收集 `outputs/` 下的普通文件，限制文件数量、单文件和总大小。
- Compose 中 runner 不映射宿主机端口，使用独立内部网络、只读根文件系统、非 root、`cap_drop: ALL`、`no-new-privileges` 和 `tmpfs`。
- 每次执行结束后删除临时目录。
- 第一阶段每个 runner 实例串行执行任务，并在入口退出或超时后终止整个进程组，避免同实例不同工作区的临时目录重叠。

第一阶段隔离边界是“runner 容器与后端隔离”，不是“每次运行独立虚拟化”。脚本与 runner 控制进程仍处于同一容器，因此只适用于受控或已审核 Skill。生产 SaaS 不应把这一阶段标记为可运行任意不可信代码；下一阶段必须把一次执行映射为一次性 Kubernetes Job，并使用 gVisor、Kata Containers 或同等级运行时，同时配置默认拒绝的 NetworkPolicy。

当前执行门禁已要求 `workspace_skills.trust_status=verified`：未验证 Skill 不会被加入
`run_user_skill` 的可用目录，即使绕过目录直接请求也会由服务层拒绝。工作区权限继续由
认证上下文约束。尚未完成的是人工审核/授权流程、发布签名和逐次执行审批；因此普通上传
包默认仍不可执行，不能把当前 runner 宣称为任意不可信代码沙箱。

## 7. API 契约

后端调用 runner：

```http
POST /v1/runs
Authorization: Bearer <internal-token>
Content-Type: application/json
```

请求包含 `runId`、Skill 身份信息、包 SHA-256、Base64 ZIP、执行参数和平台裁剪后的超时。响应包含状态、退出码、耗时、截断后的 stdout/stderr，以及 Base64 产物列表。

Base64 传输是第一阶段的受限同步协议，适合当前 Skill 包和文档产物上限。后续异步任务和大文件改为任务票据加对象存储直传，不改变 Agent 工具层契约。

## 8. Agent 工具语义

- `load_user_skill`：读取 Skill 指令和文本资源，不执行代码。
- `run_user_skill`：执行带合法 `execution` 声明、已启用且 `trust_status=verified` 的工作区 Skill。
- `create_workspace_skill`：由 Skill 子智能体持有的创建/更新入口；仅委托已验证的内置 `skill-creator`，并负责 ZIP 自动安装。
- `inspect_workspace_skill`：更新前读取已有 Skill 的指令、文本资源和包清单；随后由 `create_workspace_skill` 生成替换包。
- Agent 工具参数不接受 `workspaceId`、对象键、入口路径或执行命令；这些信息全部由后端根据当前会话和数据库记录确定。

## 9. 当前能力与问题

| 能力 | 当前状态 |
| :--- | :--- |
| 运行时 | 仅 Python `.py` 入口 |
| 容器 | Compose 中独立常驻 `qianzhi-skill-runner` |
| 并发 | 每个 runner 实例全局锁，串行 1 个任务 |
| 输入 | JSON 参数，最大 1 MiB；没有工作区文件/附件挂载 |
| 包 | 最大 20 MiB、1000 项、解压后最大 80 MiB |
| 超时/资源 | 最长 120 秒、子进程内存 512 MiB、进程数 32 |
| 产物 | 最多 50 个、单文件 20 MiB、合计 50 MiB |
| 日志 | stdout/stderr 各截断到 64 KiB，尚未独立持久化 |
| 产物下载 | 已注册 `WorkspaceFile`，全局主 Agent 和文件中心可下载 |
| 任务治理 | 没有 Skill Run 表、持久化队列、取消、重试和运行历史 |
| 隔离强度 | 共享容器内受限子进程，不适合任意不可信代码 |
| 依赖 | runner 镜像固定依赖，不支持 Skill 运行时动态安装 |
| 传输 | Skill 包和产物使用同步 Base64，存在内存放大 |

## 10. 后续阶段

1. 已完成 P0 基线：执行前强制校验 `trust_status=verified` 和工作区权限；逐次用户确认与审核流仍待补。
2. 已完成首版：平台内置 `skill-creator` 使用确定性 ZIP、版本、SHA-256 和
   `builtin + verified` 工作区物化；发布签名和多版本目录仍待补齐。
3. P1：增加 Skill Run 数据表、异步队列、取消、重试和执行历史。
4. P1：支持受控的工作区输入文件挂载，供文档编辑类 Skill 使用。
5. P1：将同步 Base64 产物协议替换为一次性上传票据。
6. P2：每次运行使用一次性容器或 Kubernetes Job。
7. P2：增加依赖锁文件、构建期预装依赖和可信发布签名。
8. P2：对需要外网的 Skill 增加显式权限审批、域名白名单和 SSRF 代理。

平台内置 Skill 的目录、版本和工作区物化方案见
[`BUILTIN_SKILLS_ARCHITECTURE.md`](BUILTIN_SKILLS_ARCHITECTURE.md)。

## 11. 本地验证示例

仓库提供 [`backend/runtimes/skill_runner/examples/word-report`](../../../backend/runtimes/skill_runner/examples/word-report/) 示例。将该目录中的 `SKILL.md` 和 `scripts/` 作为 ZIP 根目录压缩后，在集成页面上传；随后让全局主 Agent 执行 `word-report`，参数示例：

```json
{
  "title": "月度总结",
  "content": "这是由 qianzhi-skill-runner 生成的 Word 文档。"
}
```
