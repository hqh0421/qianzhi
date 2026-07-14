"""模型配置服务。"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.model.auth import mask_api_key, normalize_api_key
from app.libs.encryption import is_masked_secret, mask_secret
from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.rerank.rerank_model import ModelReranker
from app.core.model.provider import ModelResponse
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger
from app.repositories.model_repository import ModelConfigRepository
from app.schemas.model import ModelCatalogRequest, ModelCatalogResponse
from app.utils.datetime import format_datetime

logger = get_logger("service.model")

DEFAULT_PROVIDER_META = {
    "openai": {
        "name": "OpenAI",
        "description": "适合通用文本生成与 embedding，默认保留入口。",
        "shortLabel": "O",
        "vendor": "openai",
        "supportedTypes": ["llm", "text-embedding", "rerank"],
        "credentialBaseUrl": "https://api.openai.com/v1",
        "credentialFullUrl": False,
        "docsUrl": "https://platform.openai.com/docs",
    },
    "anthropic": {
        "name": "Anthropic",
        "description": "适合高质量对话和长上下文场景，默认保留入口。",
        "shortLabel": "A",
        "vendor": "anthropic",
        "supportedTypes": ["llm", "text-embedding", "rerank"],
        "credentialBaseUrl": "https://api.anthropic.com",
        "credentialFullUrl": False,
        "docsUrl": "https://docs.anthropic.com",
    },
    "ollama": {
        "name": "Ollama",
        "description": "本地模型服务，适合离线或内网部署场景。",
        "shortLabel": "Ol",
        "vendor": "ollama",
        "supportedTypes": ["llm", "text-embedding", "rerank"],
        "credentialBaseUrl": "http://localhost:11434/v1",
        "credentialFullUrl": False,
        "docsUrl": "https://ollama.com/library",
    },
}


class ModelConfigService:
    """模型配置业务逻辑。"""

    def __init__(self, session: AsyncSession):
        self._repo = ModelConfigRepository(session)

    async def get_config(self, tenant_id: str | None = None):
        """兼容旧接口：返回默认 llm。"""
        return await self.get_default_config("llm", tenant_id)

    async def get_default_config(self, model_type: str, tenant_id: str | None = None):
        return await self._repo.get_default_by_type(model_type, tenant_id)

    async def get_config_by_id(
        self,
        config_id: str,
        model_type: str | None = None,
        tenant_id: str | None = None,
    ):
        return await self._repo.get_enabled_by_id(config_id, model_type, tenant_id)

    async def resolve_config(
        self,
        model_type: str,
        provider_id: str | None = None,
        model: str | None = None,
        tenant_id: str | None = None,
    ):
        if provider_id and model:
            matched = await self._repo.find_by_provider_model(
                provider_id=provider_id,
                model=model,
                model_type=model_type,
                tenant_id=tenant_id,
            )
            if matched:
                return matched
        return await self.get_default_config(model_type, tenant_id)

    async def get_catalog(self, tenant_id: str | None = None) -> ModelCatalogResponse:
        configs = await self._repo.list_all(tenant_id)
        providers = []
        for provider_id, meta in DEFAULT_PROVIDER_META.items():
            provider_models = []
            provider_configs = [item for item in configs if item.provider_id == provider_id]
            credential_base_url = meta["credentialBaseUrl"]
            credential_full_url = meta["credentialFullUrl"]
            credential_api_key = ""
            if provider_configs:
                latest = sorted(provider_configs, key=lambda item: item.updated_at, reverse=True)[0]
                credential_base_url = latest.base_url or credential_base_url
                credential_full_url = latest.is_full_url
                credential_api_key = mask_secret(latest.api_key)

            for item in provider_configs:
                provider_models.append({
                    "id": item.id,
                    "name": item.name or item.model,
                    "type": item.model_type,
                    "modelId": item.model,
                    "baseUrl": item.base_url,
                    "fullUrl": item.is_full_url,
                    "apiKey": mask_secret(item.api_key),
                    "temperature": item.temperature,
                    "max_tokens": item.max_tokens,
                    "context_window": item.context_window,
                    "thinking_mode": item.thinking_mode,
                    "is_default": item.is_default,
                    "enabled": item.enabled,
                    "createdAt": format_datetime(item.created_at),
                })

            providers.append({
                "id": provider_id,
                "name": meta["name"],
                "description": meta["description"],
                "shortLabel": meta["shortLabel"],
                "vendor": meta["vendor"],
                "supportedTypes": meta["supportedTypes"],
                "credentialBaseUrl": credential_base_url,
                "credentialFullUrl": credential_full_url,
                "credentialApiKey": credential_api_key,
                "docsUrl": meta["docsUrl"],
                "models": provider_models,
            })

        return ModelCatalogResponse.model_validate({
            "providers": providers,
            "updatedAt": max((format_datetime(item.updated_at) for item in configs), default=""),
        })

    async def save_config(
        self,
        provider_id: str,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
        tenant_id: str | None = None,
        context_window: int = 128000,
        thinking_mode: bool = False,
    ):
        if is_masked_secret(api_key):
            raise ValueError("为保护已保存的密钥，请重新输入完整 API Key 后再保存")
        await self._repo.clear_default_flags("llm", tenant_id)
        return await self._repo.create(
            provider_id=provider_id,
            model_type="llm",
            name=model,
            base_url=base_url,
            is_full_url=False,
            model=model,
            api_key=normalize_api_key(api_key),
            temperature=temperature,
            max_tokens=max_tokens,
            context_window=context_window,
            thinking_mode=thinking_mode,
            is_default=True,
            enabled=True,
            tenant_id=tenant_id,
        )

    async def save_catalog(self, body: ModelCatalogRequest, tenant_id: str | None = None) -> ModelCatalogResponse:
        # 加载已有配置，用于 upsert 时保留 created_at
        existing_configs = await self._repo.list_all(tenant_id)
        existing_map = {(c.provider_id, c.model): c for c in existing_configs}
        provider_existing_keys = {
            provider_id: sorted(items, key=lambda item: item.updated_at, reverse=True)[0].api_key
            for provider_id, items in {
                provider_id: [item for item in existing_configs if item.provider_id == provider_id]
                for provider_id in DEFAULT_PROVIDER_META
            }.items()
            if items
        }

        # 收集用户显式标记的 is_default，按类型去重：每类型只保留一个 default
        default_marked_types: set[str] = set()
        for provider in body.providers:
            for item in provider.models:
                if item.is_default and item.enabled:
                    if item.type in default_marked_types:
                        item.is_default = False
                    else:
                        default_marked_types.add(item.type)

        for provider in body.providers:
            credential_base_url = provider.credential_base_url.strip()
            credential_full_url = provider.credential_full_url
            credential_api_key = provider.credential_api_key.strip()
            fallback_marked_types: set[str] = set()
            for item in provider.models:
                if item.is_default:
                    fallback_marked_types.add(item.type)

            for item in provider.models:
                auto_default = (
                    item.enabled
                    and item.type not in default_marked_types
                    and item.type not in fallback_marked_types
                )
                if auto_default:
                    default_marked_types.add(item.type)
                    fallback_marked_types.add(item.type)

                key = (provider.id, item.model_id.strip())
                existing = existing_map.pop(key, None)

                submitted_api_key = item.api_key or credential_api_key
                if is_masked_secret(submitted_api_key):
                    resolved_api_key = existing.api_key if existing else provider_existing_keys.get(provider.id, "")
                else:
                    resolved_api_key = normalize_api_key(submitted_api_key)

                if existing:
                    # 已有配置：更新字段，保留 created_at
                    await self._repo.upsert(
                        existing=existing,
                        provider_id=provider.id,
                        model_type=item.type,
                        name=item.name.strip(),
                        base_url=(item.base_url or credential_base_url).strip(),
                        is_full_url=item.is_full_url if item.is_full_url is not None else credential_full_url,
                        model=item.model_id.strip(),
                        api_key=resolved_api_key,
                        temperature=item.temperature,
                        max_tokens=item.max_tokens,
                        context_window=item.context_window,
                        thinking_mode=item.thinking_mode,
                        is_default=item.is_default or auto_default,
                        enabled=item.enabled,
                    )
                else:
                    # 新增配置
                    new_config = await self._repo.create(
                        provider_id=provider.id,
                        model_type=item.type,
                        name=item.name.strip(),
                        base_url=(item.base_url or credential_base_url).strip(),
                        is_full_url=item.is_full_url if item.is_full_url is not None else credential_full_url,
                        model=item.model_id.strip(),
                        api_key=resolved_api_key,
                        temperature=item.temperature,
                        max_tokens=item.max_tokens,
                        context_window=item.context_window,
                        thinking_mode=item.thinking_mode,
                        is_default=item.is_default or auto_default,
                        enabled=item.enabled,
                        tenant_id=tenant_id,
                    )

        # 删除不再存在的配置
        removed_ids = [c.id for c in existing_map.values()]
        if removed_ids:
            await self._repo.delete_by_ids(removed_ids)

        return await self.get_catalog(tenant_id)


async def test_model_connection(
    provider_id: str,
    model_type: str,
    base_url: str,
    is_full_url: bool,
    model: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
) -> tuple[bool, str]:
    """测试模型连接。返回 (是否成功, 消息)。不依赖 DB session。"""
    normalized_api_key = normalize_api_key(api_key)
    if provider_id == "ollama" and not normalized_api_key:
        normalized_api_key = "ollama"

    if not normalized_api_key:
        logger.warning("Test failed: missing API key for provider=%s", provider_id)
        return False, "缺少访问密钥。"

    try:
        logger.info(
            "Testing connection: provider=%s type=%s model=%s base_url=%s apiKey=%s",
            provider_id,
            model_type,
            model,
            base_url,
            mask_api_key(normalized_api_key),
        )
        if model_type == "text-embedding":
            embedding = OpenAIEmbedding(
                base_url=base_url,
                is_full_url=is_full_url,
                api_key=normalized_api_key,
                model=model,
            )
            vector = await embedding.embed_query("test connection")
            dimension = len(vector)
            return True, f"Embedding 连接测试通过。向量维度 {dimension}。"

        if model_type == "rerank":
            reranker = ModelReranker(
                base_url=base_url,
                is_full_url=is_full_url,
                api_key=normalized_api_key,
                model=model,
            )
            docs = [
                Document(page_content="苹果是一种水果。", metadata={}),
                Document(page_content="模型连接测试文档。", metadata={}),
            ]
            reranked = await reranker.rerank("水果", docs, top_k=1)
            return True, f"Rerank 连接测试通过。返回 {len(reranked)} 条结果。"

        provider = create_provider(provider_id, base_url, normalized_api_key, is_full_url=is_full_url)
        response: ModelResponse = await provider.chat_completion(
            model=model,
            messages=[{"role": "user", "content": "Hello, reply with one word."}],
            temperature=temperature,
            max_tokens=50,
        )
        logger.info("Test passed: model=%s", model)
        return True, f"LLM 连接测试通过。模型返回：{response.text[:100]}"
    except Exception as e:
        logger.error("Test failed: provider=%s error=%s", provider_id, str(e)[:200])
        return False, f"连接测试失败：{str(e)[:200]}"
