# 内置通用 Skill 目录与交付方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-07-31

## 1. 当前结论

千智当前已经具备工作区 Skill 的创建、包上传、远程安装、MinIO 存储、渐进式加载和
受控 Python 执行能力，并已落地第一版仓库级“内置 Skill”目录和 `skill-creator`。
内置 Skill 不是在新工作区插入一段 Markdown，而是带版本、来源、信任、升级和工作区
物化策略的完整标准包。

推荐采用两层模型：

```text
平台内置目录（只读、版本化、平台审核）
  -> 首次列出或加载时在工作区物化
  -> 完整包复制到 workspace/{workspaceId}/skills/{skillId}/...
  -> workspace_skills 保存工作区绑定、版本、哈希、启用状态
  -> 通用 Skill 通过 load_user_skill / run_user_skill 使用
  -> Skill 创建和更新通过 create_workspace_skill / inspect_workspace_skill 编排
```

这样继续满足 Skill 包按工作区隔离的要求，同时允许平台统一发布和升级内置能力。

## 2. Codex 当前 Skill 清单

以下清单来自 2026-07-27 本机 Codex 安装快照。截图中的“已安装”混合了系统 Skill 和
用户安装 Skill，并不全是系统内置。

### 2.1 系统 Skill

| Skill | UI 名称 | 主要能力 | 对千智的可移植性 |
| :--- | :--- | :--- | :--- |
| `imagegen` | Image Gen | 调用图像生成/编辑工具 | 依赖原生图像工具，不应直接放进 Python runner |
| `openai-docs` | OpenAI Docs | 官方文档、Codex 和模型迁移查询 | 依赖 OpenAI Docs MCP/联网检索 |
| `plugin-creator` | Plugin Creator | 创建 Codex Plugin 和 marketplace 元数据 | Codex 专属格式，千智建立 Plugin 模型后再适配 |
| `review-agent` | Review Agent | 只读审查代码变更 | 依赖 Git 仓库和工作目录授权，当前 runner 不挂载项目 |
| `skill-creator` | Skill Creator | 创建、更新并校验 Skill 包 | 最适合作为千智第一批内置 Skill |
| `skill-installer` | Skill Installer | 从 curated/GitHub 来源安装 Skill | 应适配为后端安装能力，不应让 runner 持有平台凭据 |

### 2.2 当前用户安装 Skill

| Skill | UI 名称 | 主要能力 | 对千智的可移植性 |
| :--- | :--- | :--- | :--- |
| `doc` | Word Docs | 创建、编辑和检查 DOCX | 可适配；runner 已包含 `python-docx` |
| `pdf` | PDF Skill | 创建、编辑和检查 PDF | 基础创建可适配；复杂渲染需补 Poppler/LibreOffice |
| `playwright` | Playwright CLI Skill | 自动化真实浏览器 | 应进入独立浏览器运行时，不应并入当前 runner |
| `sora` | Sora Video Generation Skill | 生成、编辑和管理 Sora 视频 | 应作为异步 API Tool，凭据走 Credential |
| `search-xiaohongshu-notes-comments-script` | Search Xiaohongshu Notes Script | 本地登录和内容抓取 | 用户定制 Skill，不属于通用内置候选 |

Codex Skill 包的通用结构值得复用：

```text
skill-name/
├── SKILL.md
├── agents/openai.yaml     # UI 名称、简介、图标和默认提示词
├── scripts/               # 可选
├── references/            # 可选，按需加载
└── assets/                # 可选，模板、图标、字体等
```

千智当前会保留包内文件，但尚未解析 `agents/openai.yaml`。第一阶段可以继续以
`SKILL.md` 的 `name/description` 为触发元数据，后续再增加 UI 元数据规范。

## 3. 千智内置 Skill 数据与包模型

### 3.1 第一阶段：仓库清单 + 工作区物化

新增建议目录：

```text
backend/builtin_skills/
├── catalog.yaml
├── skill-creator/
├── word-docs/
├── pdf-report/
├── spreadsheet-report/
└── presentation-report/
```

`catalog.yaml` 只记录平台目录元数据和版本；每个 Skill 仍是完整标准包。发布时校验并生成
固定 SHA-256。安装到工作区时：

1. 根据 `builtinKey + version` 读取受信任平台包。
2. 服务端复制完整包到工作区 MinIO 路径。
3. 写入或更新 `workspace_skills`。
4. 设置 `source_type=builtin`、`source_ref=<version>`、`trust_status=verified`。
5. 在 `package_manifest.source` 记录 `builtinKey`、平台版本和原始哈希。
6. 系统内置包不能编辑或删除；当前默认启用，可从管理页显式同步仓库中的最新内置版本。
7. 用户需要编辑时创建 `manual` 副本，并记录 `forkedFrom`，不覆盖内置版本。

第一阶段可复用现有表字段，无需立即新建平台目录表；当内置目录需要后台发布、灰度和多版本
治理时，再增加独立 `builtin_skills` / `builtin_skill_versions` 表。

### 3.2 当前接入点与后续 API

当前第一版不增加独立目录表和安装端点。`WorkspaceSkillService.list_skills()` 会幂等安装
当前工作区尚未物化的系统内置包；`POST /skills/{skillId}/sync` 用于显式更新已有内置包。
列表请求会提交首次物化事务，Agent 构建动态工具目录时也会执行同一检查。

以下目录 API 留作多版本、灰度和可选安装阶段：

| 端点 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/skills/builtins` | GET | 列出平台内置目录及当前工作区安装状态 |
| `/skills/builtins/{key}/install` | POST | 把指定版本物化到当前工作区 |
| `/skills/{skillId}/upgrade` | POST | 显式升级到指定内置版本 |
| `/skills/{skillId}/fork` | POST | 创建可编辑的工作区副本 |

升级必须显式执行，不能在应用启动时静默覆盖工作区 Skill。

## 4. 首批内置 Skill 建议

### P0：优先落地

1. `skill-creator`
   - 复用 Codex 的简洁、渐进式披露和包校验原则。
   - 第一版支持根据结构化参数生成 `SKILL.md`、可选资源文件和 ZIP 产物。
   - ZIP 作为 `WorkspaceFile` 返回，用户可在全局主 Agent 对话中下载。
   - 全局主 Agent 委派 Skill 子智能体，由其通过 `create_workspace_skill` 调用；Tool 只委托
     受信任内置创建器，默认安装生成结果。
   - 更新前通过 `inspect_workspace_skill` 读取现有文本资源和 `contentHash`，再以
     `operation=update`、同名和该哈希重新生成；拒绝同名创建覆盖及检查后的过期更新。
2. `word-docs`
   - 使用 runner 已有 `python-docx`，生成 DOCX 并返回下载文件。
3. `pdf-report`
   - 使用 `reportlab` 生成基础 PDF；复杂编辑和视觉校验后续补系统依赖。
4. `spreadsheet-report`
   - 使用 `openpyxl` / `xlsxwriter` 生成 XLSX。
5. `presentation-report`
   - 使用 `python-pptx` 生成 PPTX。

### P1：先补平台能力再提供

- `skill-installer`：先增加内置目录安装 API、执行确认、信任和审计。
- `openai-docs`：先接官方 Docs MCP 或限定官方域名的检索工具。
- `review-agent`：先设计代码仓库只读挂载、Git diff 输入和执行审计。

### P2：使用专用运行时或原生工具

- `imagegen`：原生图像生成 Tool。
- `playwright`：独立浏览器服务或一次性浏览器容器。
- `sora`：带 Credential、异步任务、轮询和产物回传的视频 Tool。

## 5. 与 Skill Runner 的边界

内置不等于可以绕过 runner。只要 Skill 声明了 Python 入口，就继续走
`qianzhi-skill-runner`；纯指令 Skill 只走 `load_user_skill`。

平台内置可执行 Skill 还必须满足：

- 包哈希与平台发布清单一致。
- `trust_status=verified`。
- 入口、运行时和依赖属于平台 allowlist。
- 不向 runner 注入数据库、MinIO、模型或第三方 API 长期凭据。
- 生成文件只允许写入 `QIANZHI_SKILL_OUTPUT_DIR`。

需要浏览器、外部 API、长期凭据、异步轮询或代码仓库挂载的能力，应作为原生 Tool、MCP
或专用运行时实现，不应因为它以 Skill 形式展示就强行放进通用 Python runner。

## 6. 当前阻塞项

| 问题 | 当前状态 | 内置 Skill 上线要求 |
| :--- | :--- | :--- |
| 仓库级内置目录和首次物化 | 已实现；独立目录 API 待多版本阶段增加 | 当前可用 |
| `source_type=builtin` 生命周期 | 已实现安装、同步、禁止覆盖/编辑/删除 | 当前可用 |
| `trust_status` 执行门禁 | 已强制要求 `verified`；未验证 Skill 不进入执行目录且直接调用会被拒绝 | 当前可用 |
| 平台包固定哈希 | 已确定性打包并记录 SHA-256；发布签名待实现 | P1 |
| Skill Run 审计表 | 未实现 | P1 |
| 单实例并发 | 每个 runner 实例串行 1 个任务 | P1 |
| 每次运行独立容器 | 未实现 | SaaS 运行不可信 Skill 前必须 |
| 输入附件挂载 | 仅支持 JSON 参数 | 更新/编辑文档类 Skill 前补齐 |
| 运行时依赖 | 固定 Python 依赖，不支持按 Skill 安装 | 建立平台依赖 allowlist |

## 7. 实施顺序

1. 已实现仓库内置目录、工作区物化、版本、来源和内置包 `verified` 标记。
2. 已实现 `verified` 执行门禁，普通上传和 AI 生成的未验证包默认不可执行。
3. 已交付 `skill-creator` 的生成、自动安装、检查和迭代更新闭环；创建/更新入口为专用 Tool。
4. 下一步交付 Word/PDF/XLSX/PPTX 四个文档产物 Skill。
5. 增加运行记录、审批、取消、重试和并发队列。
6. 再接需要浏览器、外部凭据或异步任务的 Skill。
