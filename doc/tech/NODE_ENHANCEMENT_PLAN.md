# 工作流节点增强计划

> 基于 NODE_ELEMENTS.md 策略，2026-07-31

## 核心原则

根据 NODE_ELEMENTS.md 的分析，**不应该**继续添加大量新的核心节点类型（如 Gmail、Slack、Notion 等具体 SaaS 集成）。

**应该**收敛到：
- 固定的核心节点壳（流程骨架）
- 动态工具生态（通过 `tool` 节点、`agent.tools`、MCP 等来承载外部能力）

## 一、优先完善现有占位节点

当前以下节点在前端已注册，但后端只有 stub 或简化实现：

| 节点 | 当前状态 | 优先级 |
|------|---------|-------|
| `parallel` | 明确失败 stub | P0 |
| `human_in_the_loop` | 明确失败 stub | P0 |
| `tts` | 明确失败 stub | P0 |
| `subflow` | 明确失败 stub | P1 |
| `error` | 简化降级处理 | P1 |
| `loop` / `iteration` | 简化实现 | P1 |

## 二、增强现有核心节点

当前已有但能力较薄弱的核心节点：

| 节点 | 当前能力 | 增强建议 |
|------|---------|---------|
| `list` | normalize、length、first、last、join、slice、filter_empty | 增加 map、filter、reduce、sort、unique、group 等 |
| `json` | parse、extract/get、set、stringify | 增加 JSONPath、JSON Schema 验证、合并、差异比较等 |
| `variable` / `var-agg` | 基础变量赋值/聚合 | 增加类型转换、深度合并等 |

## 三、补充缺失的核心数据处理节点

只添加真正属于"流程骨架"的数据处理能力，不添加具体 SaaS 集成：

| 节点 | 说明 | 优先级 | 参考来源 |
|------|------|-------|---------|
| `merge` | 合并多个数据源（对象合并、数组拼接、集合运算等） | P0 | n8n、Dify |
| `extract` | 数据提取（JSONPath、XPath、正则、CSS 选择器） | P0 | n8n |
| `aggregate` | 数据聚合（count、sum、avg、max、min、groupBy） | P0 | n8n |
| `edit_fields` | 字段编辑（添加、删除、重命名、修改字段） | P0 | n8n |
| `filter` | 数据过滤（按条件过滤列表项） | P0 | n8n |
| `sort` | 数据排序（单字段/多字段排序） | P0 | n8n |
| `xml_json_convert` | XML/JSON 格式互转 | P1 | n8n |
| `move_binary_data` | 二进制数据处理（Base64、Buffer、File 互转） | P1 | n8n |
| `read_write_binary_files` | 二进制文件读写 | P1 | n8n |

**注意**：如果这些能力可以被 `list`、`json`、`code` 节点覆盖，或者可以通过 tool 实现，就不必新增独立节点。

## 四、外部集成的正确实现方式

以下能力**不应该**做成新的核心节点类型：

- Gmail、Slack、Discord、企业微信 等 IM/邮件
- Google Sheets、Airtable、Notion 等文档/表格
- GitHub、GitLab 等开发工具
- PostgreSQL、MySQL、MongoDB、Redis 等数据库
- Stripe、PayPal 等支付
- Hugging Face、Replicate 等 AI 服务

**正确实现方式**：

1. **通过 `tool` 节点**：统一工具调用入口
2. **通过 `agent.tools`**：让 Agent 自主选择调用
3. **通过 MCP 协议**：动态工具发现和调用
4. **通过 `skill`**：封装成可复用的工作流技能

## 五、实施阶段

### Phase 1：完善现有 stub 节点（P0）
- `parallel` 并行分支汇合
- `human_in_the_loop` 人工审批
- `tts` 文本转语音

### Phase 2：增强现有节点能力（P0）
- `list` 节点能力增强
- `json` 节点能力增强

### Phase 3：补充核心数据处理节点（可选）
- 评估哪些能力真的需要独立节点，哪些可以被现有节点覆盖

## 六、代码示例：如何增强现有 `list` 节点

见 `backend/app/core/nodes/handlers/_list.py` 增强版本。
