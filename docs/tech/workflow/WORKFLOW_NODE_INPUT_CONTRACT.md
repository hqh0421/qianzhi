# 工作流节点定义、生成与运行输入统一契约

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

版本：1.0  
生效日期：2026-08-21  
状态：规范性架构基线（Normative）

产品范围：[V1 工作流自动化（历史）](../../HISTORY.md)、[V2 工作流生产化](../../prd/modules/03-workflow-production.md)

本文是千智工作流“节点定义、工作流生成、输入配置、单节点测试和完整流程执行”的权威契约。后续重构、兼容、导入、Copilot 生成、前端交互和执行器改造不得改变本文语义；确需变更时，必须按本文第 11 节完成架构评审、迁移方案和契约测试，不能通过局部兼容或隐式回退改变标准。

## 1. 不可变原则

1. **工作流入口输入、节点数据输入、单节点测试输入是三个不同概念，禁止混用。**
2. **一个工作流只有一份规范入口输入契约。** 手动配置、AI 生成、导入、API 和 Workflow-as-Tool 必须消费同一份契约。
3. **一个节点实例的测试输入由实际未满足依赖推导。** 不得仅根据节点类型的静态端口数量决定“是否需要用户输入”。
4. **控制流与数据流分离。** `flow`/edge 决定执行路径，`dataBindings` 和变量引用决定数据依赖。
5. **运行输入始终结构化传输。** 前后端以 JSON 对象传递，禁止新增 `key=value；key=value` 等字符串协议。
6. **规范化发生在系统边界。** 历史字段只允许在导入/迁移边界读取，进入编辑、保存、发布和执行内核前必须转换成唯一规范形状。
7. **显式配置优先，默认值只做字段级回退。** 执行器不得用整段原始文本静默填充多个字段，也不得把缺失必填项当成空字符串继续执行。
8. **同一解析器服务所有 surface。** Web 手动运行、API、Webhook、Schedule、Agent、Workflow App 和单节点测试不能各自解释输入。

## 2. 三类输入的严格定义

| 概念 | 权威来源 | 含义 | 禁止事项 |
| :--- | :--- | :--- | :--- |
| 工作流入口输入 | Start 的 `config.variables` | 每次运行可由调用方提供的业务字段 | 不得从下游节点静态端口反推 |
| 节点数据输入 | `dataBindings`、变量引用、上游结构化输出 | 当前节点执行所消费的数据 | 不得等同于画布控制流端口 |
| 单节点测试输入 | 对节点实例依赖分析后的“未满足依赖” | 为独立测试临时补充的数据与 Pin Data | 不得用 `runtimeInputs ?? inputs` 机械替代依赖分析 |

`inputs` 表示节点可接收的数据端口；`outputs` 表示结构化输出端口；`runtimeInputs` 只允许声明无法从配置和引用中自动推导的特殊测试参数。`runtimeInputs` 是补充元数据，不是入口 schema，也不是单节点弹窗的唯一来源。

## 3. 规范入口字段模型

逻辑模型如下：

```ts
type WorkflowInputField = {
  key: string
  label: string
  description?: string
  type: 'string' | 'paragraph' | 'number' | 'boolean' | 'file' | 'files' | 'object' | 'array'
  required: boolean
  default?: unknown
  options?: Array<{ label: string; value: unknown }>
}
```

工作流定义中的规范持久化形状为：

```json
{
  "type": "start",
  "config": {
    "variables": [
      {
        "key": "query",
        "label": "问题",
        "description": "本次运行需要处理的问题",
        "type": "string",
        "required": true
      }
    ]
  }
}
```

约束：

- `key` 是唯一运行时身份，必须满足稳定标识符规则且在入口节点内唯一；修改 `label` 不得改变引用。
- `required` 必须显式存在；不能用字段缺失推断必填。
- `default` 保留原始类型，不能一律转成字符串。
- `options` 使用 `{label, value}`，展示值与业务值分离。
- 当前代码中的 `id`、LLM 历史 `name`、Dify 导入 `variable`、`defaultValue` 和 `text/paragraph` 属于兼容形状；迁移完成前可在边界读取，但规范写入只能使用本文形状。

## 4. 生成、手动配置与导入必须同构

工作流生成与编辑必须经过同一个管线：

```text
手动配置 / Copilot 生成 / Dify-Sim 导入 / API 创建
  → boundary adapter
  → canonicalizeWorkflowDefinition
  → schema validation
  → semantic validation
  → persistence
  → execution/publication
```

- AI 不得直接定义另一套变量字段；模型输出只是非可信候选数据。
- `edit_workflow`、整图生成、导入和普通保存必须调用同一规范化函数。
- 规范化必须幂等；同一工作流重复规范化结果不变。
- 无法无损转换的字段必须返回结构化错误，不能静默丢弃。
- 保存后的手动工作流与语义相同的 AI 生成工作流必须字节级或规范化后结构级等价。

## 5. 完整流程运行输入

所有运行入口统一接收：

```json
{
  "inputs": {
    "query": "需要处理的内容",
    "limit": 3
  }
}
```

统一解析顺序：

1. 读取规范 Start input schema；
2. 拒绝未知字段（除非版本化契约明确允许）；
3. 按 schema 转换并校验类型；
4. 调用方值优先于字段默认值；
5. 校验缺失必填项；
6. 生成不可变的结构化运行输入快照；
7. 将同一快照提供给 Start Handler、变量解析器、日志和 Workflow-as-Tool。

空字符串、`null`、字段未提供是不同状态，是否等价由字段类型和校验规则决定。文件、数组和对象不得经过字符串拼接协议。

## 6. 单节点测试输入推导

单节点测试必须针对“节点实例”执行依赖分析：

```text
节点 config 中的变量引用
+ dataBindings
+ context / vision / prompt / tool 参数等类型专用引用
+ catalog.runtimeInputs 特殊补充项
- 已有常量配置
- 可用默认值
- Pin Data 或可复用的上游输出
= 需要测试者填写的未满足依赖
```

规则：

- LLM 节点必须分析 prompt、上下文、视觉输入和结构化配置中的变量引用，采用 Dify 的实例依赖推导思想。
- Start 节点测试直接使用入口字段契约。
- 依赖上游节点时优先显示 Pin Data/历史输出选择，而不是伪装成新的工作流入口字段。
- 弹窗只有在依赖集合确实为空时才能显示“无需输入”。
- 单节点测试输入只在本次运行有效，不写回节点配置，不改变完整流程的入口契约。

## 7. 节点执行上下文

执行器向 Handler 提供的输入至少分层保存：

```text
workflowInputs   本次运行的规范入口对象
resolvedConfig   解析变量引用和 dataBindings 后的节点配置
portInputs       按数据端口组织的上游值
upstreamOutputs  按上游节点组织的结构化输出
testOverrides    单节点测试的临时值/Pin Data，仅测试模式存在
```

`user_input` 可在迁移期作为兼容视图存在，但不得继续作为新 Handler 的主输入协议。新节点必须读取结构化字段；不得使用 `upstream or user_input` 一类真值回退掩盖缺参。

## 8. 与 Dify、Sim 的对齐原则

- 采用 **Dify** 的单节点实例依赖分析：根据节点实际引用的变量、上下文和文件输入生成测试表单。
- 采用 **Sim** 的统一入口格式思想：Start 定义强类型输入格式，运行时完成类型转换、默认值处理和保留字段校验。
- 不复制两者的字段名和源码组织；千智以本契约的数据模型为准。
- 参考项目升级不得自动改变本标准，只能作为评审证据。

## 9. 兼容与迁移边界

迁移期允许读取但禁止新增写入：

| 历史形状 | 迁移目标 |
| :--- | :--- |
| `id` / `name` / `variable` | `key` |
| `defaultValue` | `default` |
| `text` | `string` |
| 字符串 `key=value；...` | JSON `inputs` 对象 |
| Handler 隐式 `user_input` 回退 | 显式结构化依赖 |

兼容适配器必须有版本、遥测和删除期限。兼容逻辑不得散落在弹窗、发布器、Handler 和执行入口中。

## 10. 强制验收矩阵

任何相关重构至少覆盖：

1. 手动与 AI 生成的相同入口定义规范化后完全相等；
2. `id/name/variable` 历史数据迁移不丢字段；
3. 完整流程、API、Workflow-as-Tool 对同一输入得到相同结构化快照；
4. 字符串、数字、布尔、文件、数组、对象的类型和默认值；
5. 缺失必填、未知字段、重复 key、非法 key 的阻断行为；
6. LLM prompt/context/vision 依赖的单节点表单推导；
7. Pin Data 满足依赖后不再要求重复输入；
8. 真正无输入节点显示“无需输入”；
9. 输入值包含中文分号、等号和多行文本时无损；
10. 前端、SSE、普通 API、发布 revision 与运行日志契约一致。

## 11. 变更控制

本文属于冻结架构原则。任何改变字段身份、输入来源、默认值优先级、类型转换、单节点依赖推导或传输结构的修改，必须同时提交：

1. 架构决策记录及向前/向后兼容分析；
2. 本文档版本升级；
3. 产品文档、节点体系、执行引擎和 Workflow-as-Tool 文档同步；
4. 数据迁移与回滚方案；
5. 第 10 节契约测试；
6. 对既有发布 revision 和运行记录的影响说明。

禁止以“临时修复”“仅前端展示”“仅兼容模型输出”为由绕过此门禁。

## 12. 当前实现差距

截至 2026-08-21，代码已具备 Catalog/Registry、`inputs/outputs/runtimeInputs/flow` 分层、Start 规范写入、结构化 Web 运行请求和初版单节点实例引用扫描，但仍有以下不符合项：

- 存量入口字段仍可能是 `id/name/variable`，目前在读取/再次保存时迁移，尚未执行离线数据迁移；
- 后端仍保留字符串 `input` 作为旧调用方的迁移兼容入口，新 Web 主链已使用 JSON `inputs`；
- 单节点弹窗已扫描 `{{start.xxx}}`，但尚未覆盖完整 Jinja AST、context/vision、工具参数和结构化选择器；
- 多个 Handler 仍使用隐式 `user_input` 回退；
- 已有手动/AI 变量形状同构单元测试，仍缺导入与浏览器端到端阻断测试。

上述内容属于必须按本标准收敛的技术债，不得把当前兼容行为反向写成新标准。
