# 节点开发规范

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

版本：v1.2
日期：2026-08-21（加入统一节点输入契约门禁）
适用范围：千智工作流所有节点类型的新增、修改、删除。

> 节点出现在 catalog 或前端面板中不等于生产可用。提交时必须明确标记真实、受限或 stub，并以 [节点元素清单](NODE_ELEMENTS.md) 和 Guardrails 测试结果为准。

> 强制基线：所有节点开发必须遵守[工作流节点定义、生成与运行输入统一契约](WORKFLOW_NODE_INPUT_CONTRACT.md)。`inputs`、入口字段和单节点测试输入不得混用。

---

## 一、目录结构

```
backend/app/core/nodes/
├── __init__.py        # 包入口
├── base.py            # NodeContext/NodeResult 数据类
├── utils.py           # 共享工具函数
├── catalog.py         # 节点 schema（copilot 动态注册）
├── registry.py        # 运行时注册
└── handlers/
    ├── __init__.py    # 统一导出
    ├── _base.py       # BaseNodeHandler 基类
    └── _xxx.py        # 每个节点一个文件
```

**原则**：所有 handler 逻辑都在 `handlers/` 目录下，不在 `nodes/` 根目录放 handler 文件。

---

## 二、新增节点四步走

### Step 1: 创建 handler 文件

在 `handlers/` 下新建 `_xxx.py`，继承 `BaseNodeHandler`：

```python
"""Xxx 节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class XxxNodeHandler(BaseNodeHandler):
    node_type = "xxx"  # 必须唯一，与 catalog.py 一致

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        # ... 业务逻辑
        return NodeExecutionResult(output="...", outputs={})
```

**命名约定**：
- 文件名：`_xxx.py`（小写下划线，前缀 `_`）
- 类名：`XxxNodeHandler`（PascalCase + `NodeHandler` 后缀）
- `node_type`：小写下划线，与 catalog key 一致

### Step 2: 导出到 `__init__.py`

```python
# handlers/__init__.py
from app.core.nodes.handlers._xxx import XxxNodeHandler
```

### Step 3: 注册到 `registry.py`

```python
# registry.py
from app.core.nodes.handlers._xxx import XxxNodeHandler

# 在 create_default_node_registry() 的 handlers 列表中添加：
XxxNodeHandler(),
```

### Step 4: 添加 schema 到 `catalog.py`

```python
# catalog.py
"xxx": {
    "type": "xxx",
    "name": "节点名称",
    "description": "节点描述。",
    "category": "ai",           # ai / logic / integration / data / communication
    "priority": "P1",           # P0 = 核心 / P1 = 重要 / P2 = 增强
    "inputs": [_port("input", "输入")],
    "outputs": [_port("output", "输出")],
    "subBlocks": [
        _field("fieldName", "字段名", "input", placeholder="提示"),
    ],
},
```

**可选 Step 5**: 前端 `registry.ts` 添加 schema（用户在画布上手动添加节点时需要）。

---

## 三、Handler 编写规范

### 3.1 基类方法

| 方法 | 用途 |
| :--- | :--- |
| `self.config(context)` | 获取原始 config（来自节点定义） |
| `self.resolved_config(context)` | 获取已解析的 config（上游输出已注入） |
| `self.upstream(context)` | 获取上游节点的输出文本 |

### 3.2 返回值规范

```python
# 成功
NodeExecutionResult(
    output="Markdown 展示文本",
    inputs={"key": "value"},    # 可选
    outputs={"result": data},   # 可选，下游节点可引用
)

# 失败
NodeExecutionResult(
    status="failed",
    output="错误描述",
    error="详细错误信息",
    selected_handles={"error"},  # 可选，条件分支
)
```

### 3.3 模板渲染

所有用户输入的字符串都需要模板渲染：

```python
from app.core.nodes.utils import render_template

render_template(
    config.get("field", ""),
    context.user_input,
    context.step_outputs,
    context.variables,
)
```

### 3.4 LLM 调用模式

需要调用 LLM 的节点（router、translate、evaluator 等），统一使用以下模式：

```python
# 1. 解析模型配置
model_config = await self._resolve_model(config, context)

# 2. 检查是否可用
if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
    from app.core.model.openai_provider import create_provider
    provider = create_provider(...)

    # 3. 调用
    response = await provider.chat_completion(
        model=self._resolve_model_name(config, model_config, context.model_config),
        messages=[...],
        temperature=..., max_tokens=...,
    )
    # 4. 返回

# 5. 降级 mock
return NodeExecutionResult(output="mock 结果")
```

### 3.5 变量引用

节点输出可以存入 `context.variables`，供后续节点引用：

```python
context.variables["myVar"] = value
context.variables[f"{context.node['id']}_result"] = value
```

### 3.6 输入分层

- `inputs` 只声明数据端口；不能据此直接生成完整流程运行表单。
- `runtimeInputs` 只声明无法从节点实例配置中推导的特殊测试参数；禁止把它当成单节点测试输入的完整列表。
- 工作流入口字段只在 Start 规范 schema 中声明。
- Handler 必须读取结构化输入和 `resolvedConfig`；新代码不得使用整段 `user_input` 兜底缺失字段。
- 需要上游值时使用显式变量引用或 `dataBindings`，单节点测试用 Pin Data 满足依赖。

---

## 四、Schema 字段类型

`catalog.py` 和 `registry.ts` 中 `subBlocks` 支持的类型：

| 类型 | 说明 | 示例 |
| :--- | :--- | :--- |
| `input` | 单行输入 | URL、名称 |
| `textarea` | 多行输入 | 提示词、JSON |
| `select` | 下拉选择 | 方法、语言 |
| `model-select` | 模型选择器 | LLM 模型 |
| `switch` | 开关 | 启用/禁用 |
| `number` | 数字输入 | 温度、超时 |
| `code` | 代码编辑器 | 代码、JSON schema |
| `file` | 文件上传 | API 文档、知识库 |

### 字段属性

```python
_field(
    "fieldName",           # 字段 ID（snake_case）
    "字段名",              # 显示名称
    "input",               # 类型
    default_value="默认值", # 可选
    placeholder="提示",    # 可选
    options=["a", "b"],    # select 类型专用
    required=True,         # 可选
)
```

### `sim` 对齐约束

从 2026-07 起，新增或修改节点时默认遵循以下约束：

1. 先保证后端 `catalog.py` 与前端 `registry.ts` 的字段名、字段类型、默认值语义一致，再补界面细节。
2. 优先服务 Copilot/子智能体编辑场景，保证 `get_block_type_metadata`、`edit_workflow`、节点面板看到的是同一套 schema。
3. 新字段若采用 `sim` 风格复合类型，必须同步评估：
   - `node-panel.tsx` 是否能渲染
   - `edit_workflow/validation.py` 是否能校验
   - Copilot 快照是否需要保留该字段摘要
4. 若只是为了兼容旧数据保留旧字段，如 `instruction`，必须在文档中标明它是兼容字段，不应再作为新增节点的主写入字段。

### 当前已使用的复合字段类型

除基础 `input` / `textarea` / `number` / `switch` 外，当前节点体系已经实际使用：

| 类型 | 用途 |
| :--- | :--- |
| `variables` | 开始节点输入变量 |
| `variable` | 变量引用 |
| `model-select` | 模型选择 |
| `end-outputs` | 结束节点输出映射 |
| `condition-builder` | 条件分支 IF/ELSE schema |
| `tool-selector` | Agent 工具选择 |
| `messages-input` | Agent 多角色消息配置 |
| `skill-selector` | Agent 技能选择 |
| `code` | 代码或 JSON Schema 编辑 |

这些类型在新增节点时，必须同时考虑前端渲染、后端校验、Copilot 编辑三条链路。

---

## 五、命名约定

| 项目 | 约定 | 示例 |
| :--- | :--- | :--- |
| node_type | snake_case，小写 | `router`, `human_in_the_loop` |
| handler 文件名 | `_xxx.py` | `_router.py`, `_human_in_the_loop.py` |
| handler 类名 | `XxxNodeHandler` | `RouterNodeHandler` |
| catalog key | 与 node_type 一致 | `"router"` |
| subBlock field id | camelCase | `"systemPrompt"`, `"timeValue"` |
| 前端 registry key | 与 node_type 一致 | `router:` |

---

## 六、分类与优先级

### category（分类）

| 值 | 说明 | 示例节点 |
| :--- | :--- | :--- |
| `ai` | AI 推理相关 | llm, agent, translate, evaluator |
| `logic` | 流程控制 | condition, loop, router, wait |
| `data` | 数据处理 | variable, datetime, calculator |
| `integration` | 外部集成 | api, knowledge, search, tool |
| `communication` | 通知通信 | slack, gmail, email |

### priority（优先级）

| 值 | 说明 |
| :--- | :--- |
| `P0` | 核心节点，必须实现完整逻辑 |
| `P1` | 重要节点，应有真实逻辑或标准 stub |
| `P2` | 增强节点，stub 可接受 |

---

## 七、注意事项

1. **不要在 `nodes/` 根目录创建 handler 文件** — 全部放 `handlers/` 目录。
2. **不要修改 `__init__.py` 的对外接口** — `from app.core.nodes.handlers import XxxHandler` 路径不变。
3. **catalog.py 是 copilot 动态注册的唯一数据源** — 改了 catalog，copilot 自动感知。
4. **前端 registry.ts 是可选的** — copilot 编辑工作流只依赖 catalog.py。
5. **stub handler 继承 `StaticMessageNodeHandler`** — 一行搞定。
6. **LLM 调用统一走 `openai_provider.create_provider()`** — 不要直接用 httpx 调 API。
7. **模板渲染用 `render_template()`** — 不要自己拼字符串。
8. **每个 handler 文件只放一个主要类** — 相关的子类可以放同一个文件（如 Notify 的 5 个渠道）。
9. **禁止创建第二套输入协议** — 手动、AI 生成、导入、API、Workflow App 和单节点测试必须通过统一规范化/解析层。
10. **禁止字符串拼接运行输入** — 新接口和重构统一传 JSON `inputs` 对象。
11. **节点输入相关修改必须补同构测试** — 至少证明手动配置和 AI 生成的等价定义规范化后相同。
