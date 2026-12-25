# 联网查询工作流节点技术契约

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

> 状态：已落地
> 最后同步：2026-08-11
> 节点类型：`search`

本文档是工作流“联网查询”节点的权威契约。后续修改节点执行逻辑、前端配置或 AI 助手节点声明时，必须同步更新本文档及契约测试。

## 1. 设计边界

工作流 `search` 节点用于可重复、可配置的确定性联网查询，不承担 Research Agent 的自主研究职责。

- 节点按照用户保存的配置执行固定流程，不自主改写任务或扩展检索轮次。
- Research Agent 可以按证据需要多轮搜索、比较来源和组织答案；两者不能混用同一套完成判定。
- 节点的增强读取只使用确定性 HTTP、浏览器渲染和公开 API 发现能力，不启用 AI 浏览器兜底。
- 登录、验证码、访问控制、写操作以及需要用户身份的页面不属于自动抓取范围。

## 2. 三层查询模式

配置字段为 `fetchMode`，新节点默认值为 `static`。

| 模式 | 执行流程 | 适用场景 |
| --- | --- | --- |
| `search_only` | 仅调用 `web_search` | 只需要标题、URL、摘要等静态条目 |
| `static` | `web_search` 后并发调用 `web_fetch` | 默认模式；需要读取普通新闻、技术博客、公告正文 |
| `enhanced` | 先执行静态读取，只对 `requiresBrowser` 页面调用 `web_retrieve(auto)` | 明确存在 JavaScript 空壳或动态内容缺失 |

增强模式必须遵守以下规则：

1. 先静态读取，不能无条件启动浏览器。
2. 只有状态为 `dynamic_required` 的结果可以升级。
3. 单节点最多增强 3 条，由 `dynamicMaxResults` 控制，默认 1 条。
4. 调用 `web_retrieve` 时固定 `allow_ai_fallback=false`。
5. 401/403、429、登录、验证码和普通网络失败不得通过浏览器绕行。

## 3. 配置契约

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `query` | string | - | 必填，支持工作流模板变量 |
| `fetchMode` | enum | `static` | `search_only`、`static` 或 `enhanced` |
| `engines` | string | 空 | 逗号分隔的搜索引擎；空值使用平台默认配置 |
| `lang` | enum | `zh` | `zh`、`en` 或 `auto` |
| `recallMode` | enum | `auto` | `auto`、`focused`、`balanced` 或 `broad` |
| `maxResults` | number | 自动 | 搜索条目上限 |
| `fetchMaxResults` | number | 3 | 静态读取前 N 条，范围 0–3 |
| `fetchMaxChars` | number | 12000 | 每页返回字符上限，范围 1000–30000 |
| `dynamicMaxResults` | number | 1 | 增强读取上限，范围 0–3，仅 `enhanced` 可见 |
| `timeRange` | enum | 空 | 空、`day`、`month` 或 `year` |
| `searxngUrl` | string | 空 | 可选的 SearXNG 地址覆盖 |

前端显示条件：

- `fetchMaxResults`、`fetchMaxChars`：仅在 `static` 或 `enhanced` 显示。
- `dynamicMaxResults`：仅在 `enhanced` 显示。

### 3.1 旧工作流兼容

旧配置未包含 `fetchMode` 时继续识别 `fetchPages`：

- `fetchPages=true` 或缺省：映射为 `static`。
- `fetchPages=false`：映射为 `search_only`。

`fetchPages` 只作为运行时兼容字段保留，不应继续出现在新节点配置和 AI 助手声明中。删除兼容逻辑前必须先完成存量工作流迁移。

## 4. 输出契约

| 输出 | 类型 | 说明 |
| --- | --- | --- |
| `output` | string | 适合直接传给文本节点的摘要 |
| `results` | array | 搜索条目；已读取的条目通过 `fetch` 与正文结果逐条关联 |
| `fetchedPages` | array | 网页正文、Markdown、章节、元数据、质量、路由及错误信息 |
| `quality` | object | `web_search` 返回的整体搜索质量 |

运行结果还会携带 `fetchMode` 和 `totalResults`。`fetchedPages[].searchIndex` 是与 `results` 建立关联的稳定字段。

网页读取状态枚举：

- `success`：正文或公开 JSON 获取成功。
- `partial`：获取成功但达到字符上限。
- `dynamic_required`：静态结果确认需要动态渲染。
- `access_denied`：401/403 或访问控制。
- `rate_limited`：HTTP 429。
- `timeout`：读取超时。
- `failed`：其他失败。

下游需要完整正文时必须读取 `results[].fetch` 或 `fetchedPages`，不能依赖 `output` 中的展示摘要。

## 5. 三处声明同步规则

任何字段、默认值、选项或输出变化，都必须在同一个变更中同步：

1. 后端权威目录：`backend/app/core/nodes/catalog.py`
2. 前端配置注册：`frontend/blocks/registry.ts`
3. AI 助手暴露目录：由 `backend/app/core/agent/node_catalog.py` 从后端目录生成

API 模型 `backend/app/schemas/workflow.py` 必须保留子配置的 `condition`，否则条件显示规则会在接口序列化时丢失。

旧的文本型 AI 节点提示位于 `backend/app/services/workflow_service.py`，在其退出使用前也必须同步更新。

## 6. 实现与测试索引

- 执行器：`backend/app/core/nodes/handlers/_search.py`
- 静态网页读取：`backend/app/core/agent/tools/web_fetch.py`
- 动态升级路由：`backend/app/core/agent/tools/web_retrieval.py`
- 节点行为测试：`backend/tests/test_search_node_handler.py`
- 网页读取与升级测试：`backend/tests/test_browser_and_web_fetch_tools.py`
- AI/API 契约测试：`backend/tests/test_node_catalog_contract.py`
- 真实站点审计脚本：`backend/tests/audit_web_fetch.py`

## 7. 变更验收清单

提交涉及 `search`、`web_fetch` 或 `web_retrieve` 的改动前，至少确认：

- 三种模式的调用路径和默认值没有漂移。
- 旧 `fetchPages` 配置仍可执行。
- 前端条件字段与后端目录完全一致。
- AI 助手拿到相同字段、条件和输出声明。
- `results[].fetch.searchIndex` 与 `fetchedPages[].searchIndex` 一致。
- 增强模式没有启用 AI fallback，也不会对访问控制或限流进行浏览器绕行。
- 后端相关测试、Ruff 和前端 TypeScript 类型检查通过。
