# Model Config Notes

`model_configs` 已从单配置升级为模型目录。

## Columns

- `provider_id`: 供应商 ID
- `model_type`: `llm` / `text-embedding` / `rerank`
- `name`: 展示名称
- `base_url`: 模型服务地址
- `is_full_url`: 是否把 `base_url` 当作最终请求地址直连
- `model`: 具体模型名
- `api_key`: 访问密钥
- `temperature`: 仅 `llm` 相关
- `max_tokens`: 仅 `llm` 相关
- `is_default`: 当前类型的默认模型
- `enabled`: 是否启用

## Selection rules

- `ModelConfigService.get_config()` 兼容旧逻辑，返回默认 `llm`
- `ModelConfigService.get_config_by_id(config_id, model_type="llm")` 按模型配置记录 ID 读取启用模型，供工作流 LLM 节点下拉选择使用
- `ModelConfigService.resolve_config(model_type=...)` 按类型取默认模型
- 知识库索引和检索优先取 `text-embedding`
- 连接测试根据 `model_type` 分支执行
- `is_full_url=false` 时，后端按模型类型补全路径
- `is_full_url=true` 时，后端直接请求配置里的完整地址

## Workflow LLM node binding

LLM 节点右侧配置里的“模型”是 `model-select` 字段：

- 前端从 `/api/model-catalog` 读取模型目录。
- 下拉只展示 `type === "llm"` 且 `enabled === true` 的模型。
- 下拉值保存模型配置记录 `id`，不是裸 `model` 名称。
- 后端执行 `llm` 节点时，如果 `config.model` 能命中启用的 LLM 配置记录，就使用该记录的 `provider_id`、`base_url`、`is_full_url`、`api_key`、`model`。
- 如果 `config.model` 为空、未命中或没有 session，则回退到全局默认 LLM 配置。
- 节点级 `temperature` 和 `maxTokens` 会覆盖所选模型配置里的默认值。

## Current capabilities

- LLM 运行时统一走 provider 工厂
- `openai` / OpenAI-compatible / `ollama` 走官方 OpenAI SDK 调用链
- `anthropic` 走官方 Anthropic SDK 调用链
- `text-embedding` / `rerank` 根据模型类型走独立接口
- 测试连接与运行时共用同一套配置字段和地址模式

## Files

- `backend/app/models/model_config.py`
- `backend/app/repositories/model_repository.py`
- `backend/app/services/model_service.py`
- `backend/app/api/v1/model.py`
- `backend/app/services/knowledge_service.py`
- `backend/app/tasks/knowledge_tasks.py`
