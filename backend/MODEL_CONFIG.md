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
- `ModelConfigService.resolve_config(model_type=...)` 按类型取默认模型
- 知识库索引和检索优先取 `text-embedding`
- 连接测试根据 `model_type` 分支执行
- `is_full_url=false` 时，后端按模型类型补全路径
- `is_full_url=true` 时，后端直接请求配置里的完整地址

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
