"""模型配置 Schemas。"""

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class BaseSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        alias_generator=to_camel,
        populate_by_name=True,
    )


class ModelConfigRequest(BaseSchema):
    """兼容旧单模型配置保存接口，实际写入默认 llm。"""

    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)

    id: str = Field(default="", exclude=True)
    provider_id: str = Field(default="mock", max_length=50)
    base_url: str = Field(default="local://mock", max_length=500)
    model: str = Field(default="mock-deepseek-chat", max_length=100)
    api_key: str = Field(default="", max_length=500)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=80000, ge=1, le=128000)
    context_window: int = Field(default=128000, ge=1, le=10000000)
    thinking_mode: bool = Field(default=False)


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
    dimension: int | None = None
    thinking_mode: bool = False
    is_default: bool = False
    enabled: bool = True


class CatalogModelItem(BaseSchema):
    id: str
    name: str = Field(..., min_length=1, max_length=200)
    type: str = Field(..., pattern="^(llm|text-embedding|rerank)$")
    model_id: str = Field(..., min_length=1, max_length=100, alias="modelId")
    base_url: str = Field(default="", max_length=500, alias="baseUrl")
    is_full_url: bool | None = Field(default=None, alias="fullUrl")
    api_key: str = Field(default="", max_length=500, alias="apiKey")
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=80000, ge=1, le=128000)
    context_window: int = Field(default=128000, ge=1, le=10000000)
    dimension: int | None = Field(default=None, ge=1, le=10000)
    thinking_mode: bool = Field(default=False)
    is_default: bool = Field(default=False, alias="isDefault")
    enabled: bool = True
    created_at: str = Field(..., min_length=1, alias="createdAt")


class CatalogProviderItem(BaseSchema):
    id: str = Field(..., pattern="^(openai|anthropic|ollama)$")
    name: str
    description: str
    short_label: str = Field(..., alias="shortLabel")
    vendor: str
    supported_types: list[str] = Field(..., alias="supportedTypes")
    credential_base_url: str = Field(..., alias="credentialBaseUrl")
    credential_full_url: bool = Field(default=False, alias="credentialFullUrl")
    credential_api_key: str = Field(default="", alias="credentialApiKey")
    docs_url: str = Field(..., alias="docsUrl")
    models: list[CatalogModelItem]


class ModelCatalogRequest(BaseSchema):
    providers: list[CatalogProviderItem]
    updated_at: str = Field(default="", alias="updatedAt")


class ModelCatalogResponse(BaseSchema):
    providers: list[CatalogProviderItem]
    updated_at: str = Field(default="", alias="updatedAt")


class ModelTestRequest(BaseSchema):
    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)

    provider_id: str
    model_type: str = Field(default="llm")
    base_url: str
    is_full_url: bool = Field(default=False, alias="fullUrl")
    model: str
    api_key: str = ""
    temperature: float = 0.7
    max_tokens: int = 80000


class ModelTestResponse(BaseSchema):
    ok: bool
    message: str = ""
    dimension: int | None = None
