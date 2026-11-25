"""模型配置 Schemas。"""

from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel


class BaseSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        alias_generator=to_camel,
        populate_by_name=True,
        str_strip_whitespace=True,
    )


class ModelConfigRequest(BaseSchema):
    """兼容旧单模型配置保存接口，实际写入默认 llm。"""

    model_config = ConfigDict(
        extra="ignore",
        alias_generator=to_camel,
        populate_by_name=True,
        str_strip_whitespace=True,
    )

    id: str = Field(default="", exclude=True)
    provider_id: str = Field(default="mock", pattern="^[a-z][a-z0-9_-]{0,63}$")
    base_url: str = Field(default="local://mock", max_length=500)
    model: str = Field(default="mock-deepseek-chat", min_length=1, max_length=255)
    api_key: str = Field(default="", max_length=500)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=12000, ge=1, le=128000)
    context_window: int = Field(default=128000, ge=1, le=10000000)
    thinking_mode: bool = Field(default=False)

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        return _validate_endpoint(value, allow_empty=False, allow_local_mock=True)


class ModelConfigResponse(BaseSchema):
    model_config = ConfigDict(from_attributes=True, alias_generator=to_camel, populate_by_name=True)

    id: str
    provider_id: str
    model_type: str = "llm"
    name: str = ""
    base_url: str
    is_full_url: bool = Field(default=False, alias="fullUrl")
    model: str
    api_key: str
    temperature: float
    max_tokens: int
    context_window: int = 128000
    thinking_mode: bool = False
    multimodal_enabled: bool = False
    is_default: bool = False
    enabled: bool = True


class CatalogModelItem(BaseSchema):
    id: str = Field(..., min_length=1, max_length=64, pattern="^[A-Za-z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=200)
    type: str = Field(..., pattern="^(llm|text-embedding|rerank|image-generation|video-generation|tts)$")
    model_id: str = Field(..., min_length=1, max_length=255, alias="modelId")
    base_url: str = Field(default="", max_length=500, alias="baseUrl")
    is_full_url: bool | None = Field(default=None, alias="fullUrl")
    api_key: str = Field(default="", max_length=500, alias="apiKey")
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=12000, ge=1, le=128000)
    context_window: int = Field(default=128000, ge=1, le=10000000)
    thinking_mode: bool = Field(default=False)
    multimodal_enabled: bool = Field(default=False)
    is_default: bool = Field(default=False, alias="isDefault")
    enabled: bool = True
    created_at: str = Field(..., min_length=1, alias="createdAt")

    @field_validator("base_url")
    @classmethod
    def validate_optional_base_url(cls, value: str) -> str:
        return _validate_endpoint(value, allow_empty=True, allow_local_mock=True)


class CatalogProviderItem(BaseSchema):
    # Providers are workspace-owned instances.  Besides the built-in entries,
    # users may add an OpenAI-compatible gateway or private deployment.
    id: str = Field(..., pattern="^[a-z][a-z0-9_-]{0,63}$")
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    short_label: str = Field(default="AI", min_length=1, max_length=12, alias="shortLabel")
    vendor: str = Field(default="openai-compatible", min_length=1, max_length=100)
    supported_types: list[str] = Field(
        default_factory=lambda: ["llm", "text-embedding", "rerank"],
        min_length=1,
        alias="supportedTypes",
    )
    credential_base_url: str = Field(default="", max_length=500, alias="credentialBaseUrl")
    credential_full_url: bool = Field(default=False, alias="credentialFullUrl")
    credential_api_key: str = Field(default="", max_length=500, alias="credentialApiKey")
    docs_url: str = Field(default="", max_length=500, alias="docsUrl")
    models: list[CatalogModelItem]

    @field_validator("credential_base_url")
    @classmethod
    def validate_optional_credential_url(cls, value: str) -> str:
        return _validate_endpoint(value, allow_empty=True, allow_local_mock=True)

    @field_validator("docs_url")
    @classmethod
    def validate_optional_docs_url(cls, value: str) -> str:
        return _validate_endpoint(value, allow_empty=True, allow_local_mock=False)

    @model_validator(mode="after")
    def validate_model_contract(self):
        # 与 model_provider_catalog.ALL_MODEL_TYPES 对齐；schema 层独立声明避免反向依赖服务层。
        allowed_types = {"llm", "text-embedding", "rerank", "image-generation", "video-generation", "tts"}
        supported_types = set(self.supported_types)
        if len(supported_types) != len(self.supported_types) or not supported_types <= allowed_types:
            raise ValueError("supportedTypes 包含重复或不支持的模型类型")
        seen_models: set[tuple[str, str]] = set()
        for model in self.models:
            if model.is_default and not model.enabled:
                raise ValueError(f"停用模型不能设为默认：{model.model_id}")
            if model.type not in supported_types:
                raise ValueError(f"模型 {model.model_id} 的类型不在供应商 supportedTypes 中")
            if not model.base_url and not self.credential_base_url:
                raise ValueError(f"模型 {model.model_id} 缺少基础 URL，且供应商未配置默认 URL")
            key = (model.model_id, model.type)
            if key in seen_models:
                raise ValueError(f"供应商 {self.id} 中存在重复模型：{model.model_id}/{model.type}")
            seen_models.add(key)
        return self


class ModelCatalogRequest(BaseSchema):
    providers: list[CatalogProviderItem]
    updated_at: str = Field(default="", alias="updatedAt")

    @model_validator(mode="after")
    def validate_catalog_contract(self):
        provider_ids = [provider.id for provider in self.providers]
        if len(provider_ids) != len(set(provider_ids)):
            raise ValueError("供应商标识不能重复")
        defaults: dict[str, str] = {}
        model_ids: set[str] = set()
        for provider in self.providers:
            for model in provider.models:
                if model.id in model_ids:
                    raise ValueError(f"模型配置标识不能重复：{model.id}")
                model_ids.add(model.id)
                if model.is_default and model.enabled:
                    if model.type in defaults:
                        raise ValueError(f"{model.type} 只能设置一个默认模型")
                    defaults[model.type] = model.id
        return self


class ModelCatalogResponse(BaseSchema):
    providers: list[CatalogProviderItem]
    updated_at: str = Field(default="", alias="updatedAt")


class AgentModelPolicy(BaseSchema):
    """Workspace-level model bindings for the four agent responsibilities."""

    main_model_id: str = Field(default="", max_length=64)
    planner_model_id: str = Field(default="", max_length=64)
    executor_model_id: str = Field(default="", max_length=64)
    reviewer_model_id: str = Field(default="", max_length=64)
    hard_gate_retry_limit: int = Field(default=2, ge=0, le=2)
    human_review_threshold: float = Field(default=0.7, ge=0, le=1)


class AgentModelPolicyResponse(BaseSchema):
    policy: AgentModelPolicy


class ModelTestRequest(BaseSchema):
    model_config = ConfigDict(
        extra="ignore",
        alias_generator=to_camel,
        populate_by_name=True,
        str_strip_whitespace=True,
    )

    provider_id: str = Field(..., pattern="^[a-z][a-z0-9_-]{0,63}$")
    model_type: str = Field(default="llm", pattern="^(llm|text-embedding|rerank|image-generation|video-generation|tts)$")
    base_url: str = Field(..., min_length=1, max_length=500)
    is_full_url: bool = Field(default=False, alias="fullUrl")
    model: str = Field(..., min_length=1, max_length=255)
    api_key: str = Field(default="", max_length=500)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=12000, ge=1, le=128000)
    thinking_mode: bool = Field(default=False, alias="thinkingMode")
    multimodal_enabled: bool = Field(default=False, alias="multimodalEnabled")
    model_id: str = Field(default="", max_length=100, alias="modelId")

    @field_validator("base_url")
    @classmethod
    def validate_test_url(cls, value: str) -> str:
        return _validate_endpoint(value, allow_empty=False, allow_local_mock=False)


class ModelTestResponse(BaseSchema):
    ok: bool
    message: str = ""
    thinking_disabled: bool = Field(default=False, alias="thinkingDisabled")
    multimodal_disabled: bool = Field(default=False, alias="multimodalDisabled")


class ModelEnabledRequest(BaseSchema):
    enabled: bool
    impact_hash: str = Field(default="", alias="impactHash", max_length=64)


class ModelPresetItem(BaseSchema):
    """模型市场预设条目（来源 models.dev 定时同步）。"""

    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)

    model_id: str
    name: str
    type: str
    context_window: int = 0
    max_output_tokens: int = 0
    thinking_mode: bool = False
    tool_call: bool = False
    multimodal: bool = False
    knowledge_cutoff: str = ""
    release_date: str = ""
    price_input: float | None = None
    price_output: float | None = None
    status: str = ""
    open_weights: bool = False


class ModelPresetsResponse(BaseSchema):
    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)

    provider_id: str
    mapped: bool
    presets: list[ModelPresetItem] = Field(default_factory=list)
    synced_at: str = ""


class MarketplaceSyncResponse(BaseSchema):
    ok: bool
    channel: str = ""
    source_version: str = ""
    provider_count: int = 0
    model_count: int = 0
    error: str = ""


def _validate_endpoint(value: str, *, allow_empty: bool, allow_local_mock: bool) -> str:
    normalized = value.strip()
    if not normalized and allow_empty:
        return ""
    if allow_local_mock and normalized == "local://mock":
        return normalized
    parsed = urlsplit(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("模型服务地址必须是有效的 HTTP(S) URL")
    if parsed.username or parsed.password:
        raise ValueError("模型服务地址不能包含用户名或密码")
    return normalized
