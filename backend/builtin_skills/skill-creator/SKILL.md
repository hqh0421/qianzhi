---
name: skill-creator
description: Create, update, validate, and package effective Agent Skills for the Qianzhi platform. Use when a user asks to create a new Skill, improve an existing Skill, convert repeatable work into a reusable workflow, bundle scripts/references/assets, design Skill triggering instructions, or generate an installable Skill ZIP.
---

# Skill Creator

创建结构清晰、可复用、可验证并可移植的 Agent Skill。不要只生成一个形式正确的
`SKILL.md`；要先理解真实任务，再决定哪些内容应写成指令、脚本、参考资料或资源文件。

## 1. 理解 Skill

把 Skill 看成某个专业能力的“Agent 入职手册和工具包”。它应补充通用大模型缺少的
流程知识、领域规则、固定模板和确定性操作，而不是重复解释常识。

一个完整 Skill 可以提供：

1. 专业工作流：明确多步骤任务如何执行、检查和交付。
2. 领域知识：保存业务规则、数据结构、术语、政策和质量标准。
3. 工具协作：说明何时调用文件、MCP、API 或其他平台工具。
4. 确定性脚本：把容易出错、经常重复或必须稳定的步骤固化为代码。
5. 可复用资源：提供模板、示例、图标、字体或其他输出所需素材。

不要把 Skill 当作普通提示词。好的 Skill 应让另一个没有当前对话背景的 Agent 也能
稳定完成任务。

## 2. 先判断能力应该放在哪里

在创建文件前，先选择合适的能力形态。

### 2.1 纯指令 Skill

当任务主要依赖判断、写作、分析或灵活决策，并且多种处理方式都可能正确时，只使用
`SKILL.md` 和必要的 `references/`。

适合：

- 内容策划、写作规范、代码审查规则；
- 业务分析方法、客服回复策略；
- 需要模型结合上下文灵活判断的流程。

### 2.2 带脚本的可执行 Skill

当步骤需要确定性、容易重复出错、涉及文件生成或同一段代码会被反复编写时，增加
`scripts/`，并按千智规范声明 Python 入口。

适合：

- 生成 DOCX、PDF、XLSX、PPTX 或 ZIP；
- 固定格式转换、数据校验和批量处理；
- 可在无网络、无平台凭据的 runner 中完成的计算。

只有脚本需要执行时才使用 `run_user_skill`。纯指令 Skill 使用 `load_user_skill` 即可。

### 2.3 原生 Tool、MCP 或专用运行时

不要把所有能力都塞进通用 Python runner。遇到以下情况时，优先建议原生 Tool、MCP
或专用运行时：

- 需要浏览器自动化、长期运行、异步轮询；
- 需要数据库、MinIO、模型密钥或第三方长期凭据；
- 需要自由联网、安装依赖或执行任意不可信代码；
- 需要访问平台内部事务、权限或审计能力。

Skill 可以说明如何调用这些工具，但不应复制平台凭据或绕过权限边界。

## 3. 控制自由度

根据任务风险选择指令精度。

- 高自由度：使用原则、启发式方法和文本指导。适合存在多种正确路径的任务。
- 中自由度：提供推荐步骤、伪代码、参数说明和可调整模板。适合有优选模式但允许变化的任务。
- 低自由度：使用固定脚本、严格输入和明确检查点。适合格式脆弱、结果必须一致的任务。

任务越脆弱、代价越高、格式越严格，约束就应越具体。不要用模糊描述指导一个必须精确
完成的操作，也不要用僵硬脚本限制本应由模型判断的任务。

## 4. Skill 标准结构

使用以下目录结构：

```text
skill-name/
├── SKILL.md                 # 必需：触发描述和核心工作流
├── agents/
│   └── openai.yaml          # 推荐：列表名称、简介、图标、默认提示词
├── scripts/                 # 可选：确定性执行代码
├── references/              # 可选：按需加载的详细知识
└── assets/                  # 可选：输出所需模板和素材
```

只创建任务真正需要的目录和文件。

### 4.1 SKILL.md

`SKILL.md` 包含两部分：

1. YAML frontmatter：至少包含 `name` 和 `description`。
2. Markdown body：Skill 被加载后，Agent 实际遵循的工作流程。

`description` 是自动发现的主要依据，必须同时说明：

- Skill 能做什么；
- 哪些用户请求、任务或文件类型应该触发它。

不要只写“帮助处理报告”这种泛化描述。应写成“根据项目进展创建周报；用于周报、项目状态、
交付总结和风险同步”等可判断的触发条件。

### 4.2 agents/openai.yaml

用它保存 UI 展示信息，不要把界面字段混入正文。至少考虑：

- `display_name`：面向用户的名称；
- `short_description`：列表中的简短说明；
- `default_prompt`：包含 `$skill-name` 的一条可直接使用的示例请求。

需要图标、品牌色或工具依赖时，先阅读
[references/openai_yaml.md](references/openai_yaml.md)。

### 4.3 scripts/

把需要稳定执行的逻辑放入脚本。脚本应：

- 输入明确、输出可检查；
- 使用 UTF-8；
- 不包含密钥或环境专属配置；
- 对缺失参数和非法数据给出清楚错误；
- 在实际运行环境中完成测试。

脚本不需要把所有解释写进代码；工作流和使用时机仍应在 `SKILL.md` 中写清楚。

### 4.4 references/

把只在特定场景需要的详细资料放入 references，例如：

- API 和数据库 schema；
- 公司政策、业务术语和计算口径；
- 文件格式规范和复杂示例；
- 不同供应商或不同框架的变体说明。

在 `SKILL.md` 中直接链接每个重要参考文件，并明确“什么时候必须读取”。避免引用文件
再层层引用其他文件。

### 4.5 assets/

把用于最终输出、但不需要全部加载进模型上下文的文件放入 assets，例如：

- DOCX、PPTX、XLSX 模板；
- 图片、图标、字体；
- 前端项目骨架；
- 示例数据和固定素材。

不要把业务说明文档误放到 assets；可读知识应放在 references。

## 5. 渐进式披露

按照三层上下文设计 Skill：

1. 元数据层：`name + description` 始终参与发现，应短而准确。
2. 主指令层：`SKILL.md` 在 Skill 被选择后加载，应包含完整核心流程。
3. 资源层：references、scripts 和 assets 只在相关步骤需要时加载或执行。

`SKILL.md` 不应过度裁剪。必须让 Agent 在只读取主文件后就能理解：

- 任务目标；
- 决策顺序；
- 需要读取哪些资源；
- 何时执行脚本；
- 如何验证输出；
- 什么情况应停止并向用户确认。

同时避免把所有领域资料都复制进主文件。建议让 `SKILL.md` 保持在 500 行以内；当内容
接近上限时，按主题拆入一层 references，并在主文件中建立清晰导航。

## 6. 创建或更新流程

依次执行以下步骤。只有确实不适用时才跳过。

### 步骤 1：收集具体使用示例

先理解用户会如何使用 Skill。至少确认：

- 用户会提出哪些典型请求；
- 哪些表达应该触发 Skill；
- 输入是什么，最终要交付什么；
- 成功标准、格式要求和常见失败是什么；
- 是否需要文件、脚本、外部工具或凭据。

优先询问影响架构的关键问题，不要一次抛出大量问题。如果用户已经给出充分示例，就基于
合理假设继续，并把关键假设写入设计。

### 步骤 2：规划可复用内容

逐个分析示例：

1. 如果从零完成，需要哪些步骤？
2. 哪些知识每次都会重新查找？放入 references。
3. 哪些代码每次都会重新编写？放入 scripts。
4. 哪些模板或素材会被重复使用？放入 assets。
5. 哪些步骤依赖平台工具而不是 runner？在指令中明确工具边界。

示例：

- PDF 旋转经常重复写代码，应提供 `scripts/rotate_pdf.py`。
- 财务查询反复需要表结构，应提供 `references/schema.md`。
- 网页项目反复需要相同骨架，应提供 `assets/web-starter/`。

### 步骤 3：确定名称和触发描述

名称必须：

- 只使用小写字母、数字和连字符；
- 不以连字符开头或结尾；
- 不包含连续连字符；
- 不超过 64 个字符；
- 文件夹名与 frontmatter `name` 完全一致。

优先使用短而具体的动作名称，例如 `create-weekly-report`。当工具或生态命名可以减少
歧义时，使用命名空间风格，例如 `github-review-pr`。

### 步骤 4：编写资源和主指令

先实现需要复用的脚本、参考资料和资源，再写 `SKILL.md` 进行导航和编排。

正文使用直接、可执行的祈使句，重点描述：

- 执行顺序和决策点；
- 输入不足时怎么办；
- 读取哪个参考文件；
- 调用哪个脚本或工具；
- 输出格式和验收标准；
- 错误、权限和安全边界。

不要创建与 Agent 执行无关的附加文档，例如：

- README.md；
- INSTALLATION_GUIDE.md；
- QUICK_REFERENCE.md；
- CHANGELOG.md。

### 步骤 5：生成并验证安装包

设计完成后，调用 `create_workspace_skill`。该专用 Tool 会验证并执行内置
`skill-creator`，再自动安装生成结果：

```json
{
    "name": "weekly-report",
    "description": "Create a weekly project report from structured highlights. Use for weekly status, delivery summaries, risks, and next-step planning.",
    "instructions": "# Weekly Report\n\nRead the supplied highlights. Group them into outcomes, risks, and next actions. Keep statements factual and identify missing evidence.",
    "files": [
      {
        "path": "references/report-format.md",
        "content": "# Report format\n\nUse Outcomes, Risks, and Next actions sections."
      }
    ],
    "display_name": "Weekly Report",
    "short_description": "Create concise weekly project status reports",
    "default_prompt": "Use $weekly-report to prepare this week's project update."
}
```

成功生成 ZIP 后，默认由千智后端自动安装到当前工作区，不要要求用户补充“创建并安装”
之类的提示词，也不要让用户下载后再到集成中心手动上传。不要绕过专用 Tool 直接调用
`run_user_skill`：

```json
{
  "...": "其余创建参数"
}
```

千智后端会验证 ZIP 确实由系统内置 `skill-creator` 生成，再通过现有导入管线安装到当前
工作区。安装后的 Skill 会在下一次 Agent 请求中自动进入发现列表；ZIP 同时保留为对话
产物，用户仍可下载备份。

只有当用户明确要求“仅生成安装包”“只导出 ZIP”“不要安装”时，才在调用参数顶层增加：

```json
{
  "...": "其余创建参数",
  "export_only": true
}
```

### 步骤 6：实际试用并迭代

至少用一个真实请求检查：

- description 能否正确触发；
- Agent 是否知道先做什么、后做什么；
- references 是否在需要时才被读取；
- 脚本输入、输出和报错是否清楚；
- 结果是否达到用户成功标准；
- 是否存在只有作者知道、但 Skill 没有写出的隐含假设。

失败时修改 Skill 本身，不要依赖额外对话提示来“教会”测试 Agent。

## 7. 保护验证完整性

不要只检查文件格式。使用三层验证：

1. 静态验证：检查 frontmatter、命名、路径、资源清单和 ZIP 结构。
2. 执行验证：实际运行关键脚本，检查正常输入、缺失输入和非法输入。
3. 行为验证：让一个没有作者隐含背景的 Agent 使用该 Skill 完成真实任务。

验证复杂 Skill 时，优先使用全新上下文或独立 Agent。把待验证的 Skill 包和真实用户请求
交给它，不要提前透露预期答案、已知缺陷、修复方向或作者结论。验证目标是判断 Skill
是否具有可迁移性，不是看测试者能否从提示中猜中答案。

使用类似下面的前向测试请求：

```text
使用 $weekly-report 根据这些项目事实生成本周周报。
```

不要使用：

```text
请审查 weekly-report Skill，并重点确认它能输出我们预期的三个章节。
```

后者已经泄露了验收答案，无法证明 Skill 自己是否写清楚。

前向测试时：

- 只提供任务必需的原始输入、文件、日志或样例；
- 使用至少一个常规场景和一个边界场景；
- 检查 Agent 是否主动加载正确资源；
- 检查失败时是否给出清楚、可恢复的说明；
- 不让不同测试共享上一次生成的隐藏文件或结论；
- 涉及生产系统、外部写操作、长时间运行或额外费用时，先取得用户确认。

如果 Skill 只有在测试者看到作者结论后才能成功，说明指令、资源导航或验收标准仍不完整，
应修改 Skill 后重新测试。

## 8. 本地开发工具

内置包保留了原版 Skill Creator 的开发脚本：

- `scripts/init_skill.py`：初始化标准目录、`SKILL.md` 和 `agents/openai.yaml`。
- `scripts/generate_openai_yaml.py`：根据当前 Skill 重新生成 UI 元数据。
- `scripts/quick_validate.py`：校验 frontmatter、命名和基础结构。
- `scripts/main.py`：千智 runner 使用的确定性 ZIP 生成入口。

在千智超级智能体对话中，优先通过 `create_workspace_skill` 调用 `scripts/main.py`，这样产物会自动
回传 MinIO 和文件中心。在仓库或本地开发场景中，可以直接使用初始化器和校验器：

```bash
python scripts/init_skill.py my-skill --path ./skills --resources scripts,references
python scripts/quick_validate.py ./skills/my-skill
```

初始化器产生的是待编辑模板。必须替换所有 TODO，删除不需要的示例文件，并实际运行新增
脚本；不能因为初始化命令成功就认为 Skill 已完成。

## 9. 更新已有 Skill

更新不是简单覆盖。先执行：

1. 调用 `inspect_workspace_skill` 加载已有 `SKILL.md`、文本资源和包清单。
2. 按资源清单加载需要修改的文本 references 或 scripts。
3. 明确用户要求改变了什么、哪些行为必须保持兼容。
4. 保留仍然有效的触发条件、流程和资源。
5. 删除过期、重复或相互冲突的说明。
6. 使用 `create_workspace_skill`，设置 `operation=update`、`existing_skill_name` 和检查结果中的 `existing_content_hash`，重新生成完整替换包并执行同样的验证。

当前千智 `skill-creator` 接收 JSON 文本资源，可以重建 Markdown、YAML、Python、JSON、
SVG 等文本文件；它不能通过 JSON 参数无损重建 PNG、字体、Office 模板等二进制附件。
更新含二进制资源的 Skill 时，不要假装已经保留这些文件，应明确提示用户重新提供原包或
附件，等待平台补齐输入附件挂载能力。

## 10. 千智可执行 Skill 规则

需要 Python 入口时，先阅读
[references/qianzhi-skill-format.md](references/qianzhi-skill-format.md)。

在生成参数中传入：

```json
{
  "execution": {
    "runtime": "python",
    "entrypoint": "scripts/main.py",
    "timeoutSeconds": 60
  }
}
```

并在 `files` 中提供对应的 `scripts/main.py`。

入口脚本必须：

1. 从 `QIANZHI_SKILL_INPUT` 读取 UTF-8 JSON。
2. 只把需要返回给用户的文件写入 `QIANZHI_SKILL_OUTPUT_DIR`。
3. 不依赖数据库、MinIO、模型或第三方长期凭据。
4. 不在运行时安装依赖。
5. 在失败时使用非零退出码并输出可理解的错误。

脚本生成的文件会由后端校验、上传 MinIO、注册为 `WorkspaceFile`，然后在超级智能体
对话中提供鉴权下载。

## 11. 专用 Tool 参数契约

`create_workspace_skill` 支持：

- `name`：必需；Skill 名称，会规范化为小写连字符格式。
- `description`：必需；能力和触发场景，最多 1024 个字符。
- `instructions`：必需；生成的 `SKILL.md` Markdown 正文。
- `files`：可选；`{ "path": "...", "content": "..." }` 文本文件数组。
- `display_name`：可选；UI 名称。
- `short_description`：可选；UI 简介。
- `default_prompt`：可选；包含 `$skill-name` 的示例请求。
- `execution`：可选；千智 Python 执行入口声明。
- `operation`：可选，`create` 或 `update`；更新必须提供 `existing_skill_name`。
- `existing_skill_name`：更新目标的已检查 Skill 名称；更新时 `name` 必须保持一致。
- `existing_content_hash`：更新目标经 `inspect_workspace_skill` 返回的 `contentHash`，用于拒绝检查后的并发覆盖。
- `iteration_notes`：可选；真实试用中观察到的失败或改进要求。
- `export_only`：可选；仅在用户明确要求 ZIP 而不安装时为 `true`。

`create_workspace_skill` 会在内部调用受信任的 `skill-creator` Runner，并控制安装行为：

- 默认：生成 ZIP 后自动安装到当前工作区；
- `export_only=true`：仅生成 ZIP，不安装；只在用户明确要求仅导出时使用。

自动安装得到的 Skill 来源为 `generated`，信任状态仍为 `unverified`。这表示创建链路可信，
但 Skill 内容和其中的用户脚本不会因此自动获得系统级信任。

文件路径必须是相对 POSIX 路径，不允许绝对路径、反斜杠、`..`、重复路径或自行覆盖
`SKILL.md`、`agents/openai.yaml`。生成器会限制文件数量、单文件大小和总大小。

## 12. 最终质量清单

返回 ZIP 前逐项确认：

- 名称合法，目录名和 frontmatter 一致；
- description 同时说明能力与触发场景；
- 主流程足够完整，没有过度依赖隐含背景；
- `SKILL.md` 没有无意义冗长，也没有过度裁剪；
- scripts、references、assets 的职责划分正确；
- 所有重要资源都能从 `SKILL.md` 找到，并写明读取时机；
- `agents/openai.yaml` 与当前 Skill 内容一致；
- 可执行入口真实存在，参数和产物目录符合千智协议；
- 没有密钥、缓存、虚拟环境、构建产物或路径穿越；
- 文本文件使用 UTF-8；
- ZIP 可以正常打开并包含完整文件；
- 已用至少一个真实任务验证行为，而不只是验证格式。
