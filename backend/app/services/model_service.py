"""模型配置服务。"""

import base64
import math
import secrets
import struct
import zlib
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.model.auth import mask_api_key, normalize_api_key
from app.core.model.openai_provider import create_provider
from app.core.model.provider import ModelResponse
from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
from app.core.rag.entities.document import Document
from app.core.rag.rerank.rerank_model import ModelReranker
from app.libs.encryption import is_masked_secret, mask_secret
from app.libs.logging import get_logger
from app.models.identity import Workspace
from app.models.model_config import ModelConfig
from app.repositories.model_provider_repository import ModelProviderConfigRepository
from app.repositories.model_repository import ModelConfigRepository
from app.schemas.model import ModelCatalogRequest, ModelCatalogResponse
from app.services.model_provider_catalog import ALL_MODEL_TYPES, DEFAULT_PROVIDER_META, MEDIA_MODEL_TYPES
from app.utils.datetime import format_datetime

logger = get_logger("service.model")


async def _model_multimodal_from_metadata(
    provider_id: str,
    base_url: str,
    model: str,
    api_key: str,
) -> tuple[bool | None, str]:
    """Return an authoritative modality decision when the provider exposes one."""
    if provider_id != "tongyi-qianwen":
        return None, ""
    parsed = urlsplit(base_url)
    if not parsed.scheme or not parsed.netloc:
        return None, ""
    metadata_url = urlunsplit((parsed.scheme, parsed.netloc, "/api/v1/models", "", ""))
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            response = await client.get(
                metadata_url,
                params={"model": model, "page_size": 20},
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        logger.info(
            "Model modality metadata unavailable: provider=%s model=%s error=%s",
            provider_id,
            model,
            str(exc)[:100],
        )
        return None, ""

    items = ((payload.get("output") or {}).get("models") or []) if isinstance(payload, dict) else []
    for item in items:
        if not isinstance(item, dict) or str(item.get("model") or "") != model:
            continue
        metadata = item.get("inference_metadata") or {}
        modalities = metadata.get("request_modality") if isinstance(metadata, dict) else None
        if isinstance(modalities, list):
            supports_image = any(str(value).lower() == "image" for value in modalities)
            return supports_image, (
                "模型元数据显示支持图片输入。"
                if supports_image
                else f"模型元数据显示仅支持：{', '.join(map(str, modalities)) or '未知'}。"
            )
        capabilities = item.get("capabilities")
        if isinstance(capabilities, list):
            supports_image = any(str(value).upper() in {"VU", "MULTIMODAL-OMNI"} for value in capabilities)
            return supports_image, (
                "模型能力元数据显示支持视觉理解。"
                if supports_image
                else "模型能力元数据不包含视觉理解（VU）。"
            )
    return None, ""


class ModelCatalogConflictError(RuntimeError):
    """Raised when a stale full-catalog update would overwrite newer changes."""


def _safe_url_for_log(value: str) -> str:
    parsed = urlsplit(value)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def _same_endpoint(left: str, right: str) -> bool:
    return left.strip().rstrip("/") == right.strip().rstrip("/")

class ModelConfigService:
    """模型配置业务逻辑。"""

    def __init__(self, session: AsyncSession):
        self._session = session
        self._repo = ModelConfigRepository(session)
        self._provider_repo = ModelProviderConfigRepository(session)

    async def _lock_workspace(self, workspace_id: str) -> Workspace:
        """Serialize catalog mutations within one workspace transaction."""
        result = await self._session.execute(
            select(Workspace)
            .where(Workspace.id == workspace_id)
            .with_for_update()
        )
        workspace = result.scalar_one_or_none()
        if workspace is None:
            raise ValueError("工作区不存在")
        return workspace

    async def _touch_catalog_version(self, workspace: Workspace) -> None:
        """Advance the stable catalog version even when the newest row is deleted."""
        workspace.updated_at = datetime.now(timezone.utc)
        await self._session.flush()

    async def get_config(self, workspace_id: str):
        """兼容旧接口：返回默认 llm。"""
        return await self.get_default_config("llm", workspace_id)

    async def get_default_config(self, model_type: str, workspace_id: str):
        return await self._repo.get_default_by_type(model_type, workspace_id)

    async def get_config_by_id(
        self,
        config_id: str,
        workspace_id: str,
        model_type: str | None = None,
    ):
        return await self._repo.get_enabled_by_id(config_id, workspace_id, model_type)

    async def get_provider_config(self, provider_id: str, workspace_id: str):
        return await self._provider_repo.get(provider_id, workspace_id)

    async def get_exact_config(
        self,
        model_type: str,
        workspace_id: str,
        provider_id: str,
        model: str,
    ):
        """Resolve only the requested model; never fall back to another provider."""
        return await self._repo.find_any_by_provider_model(
            provider_id=provider_id,
            model=model,
            workspace_id=workspace_id,
            model_type=model_type,
        )

    async def resolve_config(
        self,
        model_type: str,
        workspace_id: str,
        provider_id: str | None = None,
        model: str | None = None,
    ):
        if provider_id is not None or model is not None:
            if not provider_id or not model:
                return None
            return await self._repo.find_by_provider_model(
                provider_id=provider_id,
                model=model,
                workspace_id=workspace_id,
                model_type=model_type,
            )
        return await self.get_default_config(model_type, workspace_id)

    async def get_catalog(self, workspace_id: str) -> ModelCatalogResponse:
        # Read the catalog under a shared workspace lock. All catalog writers
        # take FOR UPDATE on the same row, so the payload and version token
        # cannot come from different READ COMMITTED snapshots.
        workspace_result = await self._session.execute(
            select(Workspace)
            .where(Workspace.id == workspace_id)
            .with_for_update(read=True)
        )
        workspace = workspace_result.scalar_one_or_none()
        configs = await self._repo.list_all(workspace_id)
        provider_records = await self._provider_repo.list_all(workspace_id)
        provider_record_map = {item.provider_id: item for item in provider_records}
        provider_ids = list(DEFAULT_PROVIDER_META)
        provider_ids.extend(
            sorted(
                ({item.provider_id for item in provider_records} | {item.provider_id for item in configs})
                - set(DEFAULT_PROVIDER_META)
            )
        )
        providers = []
        for provider_id in provider_ids:
            record = provider_record_map.get(provider_id)
            meta = DEFAULT_PROVIDER_META.get(provider_id)
            provider_models = []
            provider_configs = [item for item in configs if item.provider_id == provider_id]
            credential_base_url = (
                (record.credential_base_url if record else "")
                or (meta or {}).get("credentialBaseUrl", "")
            )
            credential_full_url = (
                record.credential_full_url if record else bool((meta or {}).get("credentialFullUrl", False))
            )
            credential_api_key = mask_secret(record.credential_api_key) if record else ""
            if provider_configs and record is None:
                latest = sorted(provider_configs, key=lambda item: item.updated_at, reverse=True)[0]
                credential_base_url = latest.base_url or str(credential_base_url)
                credential_full_url = latest.is_full_url
                credential_api_key = mask_secret(latest.api_key)
            supported_types = list(
                (meta or {}).get("supportedTypes")
                or (record.supported_types if record else list(ALL_MODEL_TYPES))
            )
            for model_type in ALL_MODEL_TYPES:
                has_configured_type = any(item.model_type == model_type for item in provider_configs)
                if has_configured_type and model_type not in supported_types:
                    supported_types.append(model_type)

            for item in provider_configs:
                model_api_key = item.api_key
                inherited_base_url = bool(
                    record
                    and item.base_url == record.credential_base_url
                    and item.is_full_url == record.credential_full_url
                )
                inherited_api_key = bool(
                    record
                    and model_api_key == record.credential_api_key
                )
                provider_models.append({
                    "id": item.id,
                    "name": item.name or item.model,
                    "type": item.model_type,
                    "modelId": item.model,
                    "baseUrl": "" if inherited_base_url else item.base_url,
                    "fullUrl": None if inherited_base_url else item.is_full_url,
                    "apiKey": "" if inherited_api_key else mask_secret(model_api_key),
                    "temperature": item.temperature,
                    "max_tokens": item.max_tokens,
                    "context_window": item.context_window,
                    "thinking_mode": item.thinking_mode,
                    "multimodal_enabled": item.multimodal_enabled,
                    "is_default": item.is_default,
                    "enabled": item.enabled,
                    "createdAt": format_datetime(item.created_at),
                })

            providers.append({
                "id": provider_id,
                "name": (meta or {}).get("name") or (record.name if record else provider_id),
                "description": (meta or {}).get("description") or (record.description if record else ""),
                "shortLabel": (meta or {}).get("shortLabel") or (record.short_label if record else "API"),
                "vendor": (meta or {}).get("vendor") or (record.vendor if record else "openai-compatible"),
                "supportedTypes": supported_types,
                "credentialBaseUrl": credential_base_url,
                "credentialFullUrl": credential_full_url,
                "credentialApiKey": credential_api_key,
                "docsUrl": (meta or {}).get("docsUrl") or (record.docs_url if record else ""),
                "models": provider_models,
            })

        return ModelCatalogResponse.model_validate({
            "providers": providers,
            "updatedAt": format_datetime(workspace.updated_at) if workspace else "",
        })

    async def save_config(
        self,
        provider_id: str,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
        workspace_id: str,
        context_window: int = 128000,
        thinking_mode: bool = False,
    ):
        workspace = await self._lock_workspace(workspace_id)
        if is_masked_secret(api_key):
            raise ValueError("为保护已保存的密钥，请重新输入完整 API Key 后再保存")
        normalized_api_key = normalize_api_key(api_key)
        meta = DEFAULT_PROVIDER_META.get(provider_id, {})
        await self._provider_repo.upsert(
            provider_id=provider_id,
            workspace_id=workspace_id,
            name=str(meta.get("name") or provider_id),
            description=str(meta.get("description") or "工作区自定义 OpenAI 兼容模型服务。"),
            short_label=str(meta.get("shortLabel") or "API"),
            vendor=str(meta.get("vendor") or "openai-compatible"),
            supported_types=list(meta.get("supportedTypes") or list(ALL_MODEL_TYPES)),
            credential_base_url=base_url,
            credential_full_url=False,
            credential_api_key=normalized_api_key,
            docs_url=str(meta.get("docsUrl") or ""),
        )
        await self._repo.clear_default_flags("llm", workspace_id)
        existing = await self._repo.find_any_by_provider_model(provider_id, model, workspace_id, "llm")
        if existing is not None:
            config = await self._repo.upsert(
                existing=existing,
                provider_id=provider_id,
                model_type="llm",
                name=model,
                base_url=base_url,
                is_full_url=False,
                model=model,
                api_key=normalized_api_key,
                temperature=temperature,
                max_tokens=max_tokens,
                context_window=context_window,
                thinking_mode=thinking_mode,
                is_default=True,
                enabled=True,
            )
        else:
            config = await self._repo.create(
                provider_id=provider_id,
                model_type="llm",
                name=model,
                base_url=base_url,
                is_full_url=False,
                model=model,
                api_key=normalized_api_key,
                temperature=temperature,
                max_tokens=max_tokens,
                context_window=context_window,
                thinking_mode=thinking_mode,
                is_default=True,
                enabled=True,
                workspace_id=workspace_id,
            )
        await self._touch_catalog_version(workspace)
        return config

    async def save_catalog(self, body: ModelCatalogRequest, workspace_id: str) -> ModelCatalogResponse:
        """Atomically synchronize provider instances and their model entries.

        Masked secrets preserve the existing encrypted value. Omitting a
        provider or model removes it from this workspace's catalog.
        """
        workspace = await self._lock_workspace(workspace_id)
        existing_configs = await self._repo.list_all(workspace_id)
        existing_providers = await self._provider_repo.list_all(workspace_id)
        current_updated_at = format_datetime(workspace.updated_at)
        if body.updated_at != current_updated_at:
            raise ModelCatalogConflictError("模型目录已被其他操作更新，请刷新页面后重试")
        existing_provider_map = {item.provider_id: item for item in existing_providers}
        existing_map = {(c.provider_id, c.model, c.model_type): c for c in existing_configs}
        existing_id_map = {item.id: item for item in existing_configs}
        # 收集用户显式标记的 is_default，按类型去重：每类型只保留一个 default
        default_marked_types: set[str] = set()
        for provider in body.providers:
            for item in provider.models:
                if item.is_default and item.enabled:
                    default_marked_types.add(item.type)

        # Clear first so the partial unique default index is never violated
        # while this full-catalog transaction moves a default to another row.
        for model_type in ALL_MODEL_TYPES:
            await self._repo.clear_default_flags(model_type, workspace_id)

        for provider in body.providers:
            credential_base_url = provider.credential_base_url.strip()
            credential_full_url = provider.credential_full_url
            credential_api_key = provider.credential_api_key.strip()
            existing_provider = existing_provider_map.get(provider.id)
            if is_masked_secret(credential_api_key):
                if existing_provider is None:
                    raise ValueError(f"供应商 {provider.id} 没有可保留的已保存密钥，请重新输入完整 API Key")
                endpoint_changed = (
                    not _same_endpoint(credential_base_url, existing_provider.credential_base_url)
                    or credential_full_url != existing_provider.credential_full_url
                )
                if endpoint_changed:
                    raise ValueError(f"供应商 {provider.id} 的地址已变化，请重新输入完整 API Key")
                resolved_provider_api_key = existing_provider.credential_api_key
            else:
                resolved_provider_api_key = normalize_api_key(credential_api_key)

            await self._provider_repo.upsert(
                provider_id=provider.id,
                workspace_id=workspace_id,
                name=provider.name.strip(),
                description=provider.description.strip(),
                short_label=provider.short_label.strip(),
                vendor=provider.vendor.strip(),
                supported_types=list(provider.supported_types),
                credential_base_url=credential_base_url,
                credential_full_url=credential_full_url,
                credential_api_key=resolved_provider_api_key,
                docs_url=provider.docs_url.strip(),
            )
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

                key = (provider.id, item.model_id.strip(), item.type)
                existing = existing_id_map.get(item.id)
                if existing is not None:
                    existing_map.pop((existing.provider_id, existing.model, existing.model_type), None)
                else:
                    existing = existing_map.pop(key, None)
                effective_base_url = (item.base_url or credential_base_url).strip()
                if not effective_base_url:
                    raise ValueError(f"模型 {provider.id}/{item.model_id} 缺少有效的基础 URL")
                effective_full_url = item.is_full_url if item.is_full_url is not None else credential_full_url
                inherits_provider_endpoint = not item.base_url and item.is_full_url is None

                if is_masked_secret(item.api_key):
                    if existing is None:
                        raise ValueError(f"模型 {provider.id}/{item.model_id} 没有可保留的已保存密钥")
                    endpoint_changed = (
                        not _same_endpoint(effective_base_url, existing.base_url)
                        or effective_full_url != existing.is_full_url
                    )
                    if endpoint_changed:
                        raise ValueError(f"模型 {provider.id}/{item.model_id} 的地址已变化，请重新输入完整 API Key")
                    resolved_api_key = existing.api_key
                elif item.api_key.strip():
                    resolved_api_key = normalize_api_key(item.api_key)
                else:
                    if resolved_provider_api_key and not inherits_provider_endpoint:
                        raise ValueError(
                            f"模型 {provider.id}/{item.model_id} 使用独立地址时不能继承供应商密钥，"
                            "请填写当前模型的完整 API Key"
                        )
                    resolved_api_key = resolved_provider_api_key

                if existing:
                    # 已有配置：更新字段，保留 created_at
                    await self._repo.upsert(
                        existing=existing,
                        provider_id=provider.id,
                        model_type=item.type,
                        name=item.name.strip(),
                        base_url=effective_base_url,
                        is_full_url=effective_full_url,
                        model=item.model_id.strip(),
                        api_key=resolved_api_key,
                        temperature=item.temperature,
                        max_tokens=item.max_tokens,
                        context_window=item.context_window,
                        thinking_mode=item.thinking_mode,
                        multimodal_enabled=item.multimodal_enabled,
                        is_default=item.is_default or auto_default,
                        enabled=item.enabled,
                    )
                else:
                    # 新增配置
                    await self._repo.create(
                        provider_id=provider.id,
                        model_type=item.type,
                        name=item.name.strip(),
                        base_url=effective_base_url,
                        is_full_url=effective_full_url,
                        model=item.model_id.strip(),
                        api_key=resolved_api_key,
                        temperature=item.temperature,
                        max_tokens=item.max_tokens,
                        context_window=item.context_window,
                        thinking_mode=item.thinking_mode,
                        multimodal_enabled=item.multimodal_enabled,
                        is_default=item.is_default or auto_default,
                        enabled=item.enabled,
                        workspace_id=workspace_id,
                    )

        # 删除不再存在的配置
        removed_ids = [c.id for c in existing_map.values()]
        if removed_ids:
            await self._repo.delete_by_ids(removed_ids, workspace_id)
        await self._provider_repo.delete_missing(workspace_id, {provider.id for provider in body.providers})
        await self._touch_catalog_version(workspace)

        return await self.get_catalog(workspace_id)

    async def set_default_model(self, config_id: str, model_type: str, workspace_id: str):
        workspace = await self._lock_workspace(workspace_id)
        target = await self.get_config_by_id(config_id, workspace_id, model_type)
        if target is None:
            return None
        await self._repo.clear_default_flags(model_type, workspace_id)
        target.is_default = True
        await self._touch_catalog_version(workspace)
        return target

    async def clear_default_model(self, model_type: str, workspace_id: str) -> None:
        workspace = await self._lock_workspace(workspace_id)
        await self._repo.clear_default_flags(model_type, workspace_id)
        await self._touch_catalog_version(workspace)

    async def set_model_enabled(self, config_id: str, workspace_id: str, enabled: bool):
        """Change model status and keep one explicit default per active type."""
        workspace = await self._lock_workspace(workspace_id)
        config = await self._repo.set_enabled(config_id, workspace_id, enabled)
        if config is None:
            return None
        default = await self._repo.get_explicit_default_by_type(config.model_type, workspace_id)
        if default is None:
            fallback = await self._repo.get_first_enabled_by_type(config.model_type, workspace_id)
            if fallback is not None:
                fallback.is_default = True
        await self._touch_catalog_version(workspace)
        return config

    async def disable_model_thinking(self, config_id: str, workspace_id: str) -> ModelConfig | None:
        """当连接测试发现模型不支持 thinking 时，自动关闭 thinking 模式。"""
        workspace = await self._lock_workspace(workspace_id)
        config = await self._repo.set_thinking_mode(config_id, workspace_id, False)
        if config is not None:
            await self._touch_catalog_version(workspace)
        return config

    async def disable_model_multimodal(self, config_id: str, workspace_id: str) -> ModelConfig | None:
        """当能力测试发现模型不支持图片输入时，自动关闭多模态能力。"""
        workspace = await self._lock_workspace(workspace_id)
        config = await self._repo.set_multimodal_enabled(config_id, workspace_id, False)
        if config is not None:
            await self._touch_catalog_version(workspace)
        return config


async def test_model_connection(
    provider_id: str,
    model_type: str,
    base_url: str,
    is_full_url: bool,
    model: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
    thinking_mode: bool = False,
) -> tuple[bool, str]:
    """测试模型连接。返回 (是否成功, 消息)。不依赖 DB session。"""
    normalized_api_key = normalize_api_key(api_key)
    if provider_id == "ollama" and not normalized_api_key:
        normalized_api_key = "ollama"

    if not normalized_api_key:
        logger.warning("Test failed: missing API key for provider=%s", provider_id)
        return False, "缺少访问密钥。"

    if model_type in MEDIA_MODEL_TYPES:
        # 媒体生成类型的执行协议（异步任务提交/轮询/产物）随媒体生成节点落地；
        # 当前仅做配置校验，不发起真实调用，避免用对话协议测出假失败。
        logger.info("Media model saved without live test: provider=%s type=%s model=%s", provider_id, model_type, model)
        return True, "媒体生成模型配置已保存。该类型的连通性测试将随媒体生成能力（期二）一并开放，本次未发起真实调用。"

    try:
        logger.info(
            "Testing connection: provider=%s type=%s model=%s base_url=%s apiKey=%s",
            provider_id,
            model_type,
            model,
            _safe_url_for_log(base_url),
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
            if not vector or not all(math.isfinite(float(value)) for value in vector):
                return False, "Embedding 服务返回了空向量或非法数值。"
            dimension = len(vector)
            return True, f"Embedding 连接测试通过。向量维度 {dimension}。"

        if model_type == "rerank":
            reranker = ModelReranker(
                base_url=base_url,
                is_full_url=is_full_url,
                api_key=normalized_api_key,
                model=model,
                strict=True,
            )
            docs = [
                Document(page_content="苹果是一种水果。", metadata={}),
                Document(page_content="模型连接测试文档。", metadata={}),
            ]
            reranked = await reranker.rerank("水果", docs, top_k=1)
            if not reranked:
                return False, "Rerank 服务未返回有效结果。"
            return True, f"Rerank 连接测试通过。返回 {len(reranked)} 条结果。"

        provider = create_provider(provider_id, base_url, normalized_api_key, is_full_url=is_full_url)
        try:
            response: ModelResponse = await provider.chat_completion(
                model=model,
                messages=[{"role": "user", "content": "Hello, reply with one word."}],
                temperature=temperature,
                max_tokens=50,
                thinking_level="medium" if thinking_mode else None,
            )
        finally:
            http_client = getattr(provider, "http_client", None)
            if http_client is not None:
                try:
                    await http_client.aclose()
                except Exception as close_error:
                    logger.warning("Close model test client failed: %s", str(close_error)[:100])
        if not response.text.strip():
            return False, "LLM 服务已响应，但没有返回文本内容。"
        logger.info("Test passed: model=%s", model)
        return True, f"LLM 连接测试通过。模型返回：{response.text[:100]}"
    except Exception as e:
        logger.error("Test failed: provider=%s error=%s", provider_id, str(e)[:200])
        error_text = str(e)
        normalized_error = error_text.lower()
        if "401" in normalized_error or "authenticationerror" in normalized_error or "unauthorized" in normalized_error:
            return False, (
                "连接测试失败：服务端拒绝了鉴权（HTTP 401）。请求已携带访问凭据，但该 API Key 或 AK/SK "
                "无效、已过期，或不属于当前服务地址/模型。请重新输入完整凭据并核对供应商控制台中的服务地址与权限。"
            )
        return False, f"连接测试失败：{error_text[:200]}"


async def test_model_multimodal(
    provider_id: str,
    base_url: str,
    is_full_url: bool,
    model: str,
    api_key: str,
) -> tuple[bool, str]:
    """Prefer provider metadata; use a visual challenge only when metadata is unavailable."""
    normalized_api_key = normalize_api_key(api_key)
    if provider_id == "ollama" and not normalized_api_key:
        normalized_api_key = "ollama"
    if not normalized_api_key:
        return False, "缺少访问密钥，无法验证多模态能力。"

    metadata_result, metadata_message = await _model_multimodal_from_metadata(
        provider_id,
        base_url,
        model,
        normalized_api_key,
    )
    if metadata_result is not None:
        return metadata_result, metadata_message

    color_name, color_aliases, rgb = secrets.choice((
        ("red", ("red", "红"), (255, 0, 0)),
        ("green", ("green", "绿"), (0, 180, 0)),
        ("blue", ("blue", "蓝"), (0, 80, 255)),
        ("yellow", ("yellow", "黄"), (255, 220, 0)),
        ("purple", ("purple", "紫"), (150, 40, 190)),
        ("orange", ("orange", "橙"), (255, 120, 0)),
    ))
    width = height = 32
    raw_rows = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    def png_chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(raw_rows))
        + png_chunk(b"IEND", b"")
    )
    image_data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    provider = create_provider(provider_id, base_url, normalized_api_key, is_full_url=is_full_url)
    try:
        response: ModelResponse = await provider.chat_completion(
            model=model,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": "只回答图片的主色名称，不要解释，也不要复述问题。"},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }],
            temperature=0,
            max_tokens=20,
        )
    except Exception as exc:
        return False, f"图片输入测试失败：{str(exc)[:200]}"
    finally:
        http_client = getattr(provider, "http_client", None)
        if http_client is not None:
            try:
                await http_client.aclose()
            except Exception:
                pass

    answer = response.text.strip().lower()
    if not answer:
        return False, "模型接受了图片请求，但没有返回有效文本内容。"
    if not any(alias in answer for alias in color_aliases):
        logger.info(
            "Multimodal probe failed: model=%s expectedColor=%s answer=%s",
            model,
            color_name,
            response.text[:100],
        )
        return False, f"模型接口接受了图片请求，但未读取图片内容，返回：{response.text[:100]}"
    return True, "多模态图片输入测试通过。"
