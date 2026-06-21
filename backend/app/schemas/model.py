"""模型配置 Schemas。

使用 camelCase alias 确保 JSON 输出与前端 TypeScript 类型一致：
provider_id -> providerId, base_url -> baseUrl, api_key -> apiKey, max_tokens -> maxTokens
"""

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class BaseSchema(BaseModel):
    """Schema 基类：camelCase 序列化 + 禁止 extra 字段。"""
    model_config = ConfigDict(
        extra="forbid",
        alias_generator=to_camel,
        populate_by_name=True,
    )


class ModelProviderPreset(BaseSchema):
    """模型服务商预设信息。"""

    id: str
    name: str
    description: str
    base_url: str
    default_model: str
    key_hint: str


class ModelConfigRequest(BaseSchema):
    """保存模型配置的请求体。"""

    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)

    id: str = Field(default="", exclude=True)
    provider_id: str = Field(default="mock", max_length=50)
    base_url: str = Field(default="local://mock", max_length=500)
    model: str = Field(default="mock-deepseek-chat", max_length=100)
    api_key: str = Field(default="", max_length=500)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=80000, ge=1, le=128000)


class ModelConfigResponse(BaseSchema):
    """模型配置响应。输出 camelCase：providerId, baseUrl, apiKey, maxTokens。"""

    model_config = ConfigDict(from_attributes=True, alias_generator=to_camel, populate_by_name=True)

    id: str
    provider_id: str
    base_url: str
    model: str
    api_key: str
    temperature: float
    max_tokens: int


class ModelTestRequest(BaseSchema):
    """模型连接测试请求。"""

    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)

    provider_id: str
    base_url: str
    model: str
    api_key: str = ""
    temperature: float = 0.7
    max_tokens: int = 80000


class ModelTestResponse(BaseSchema):
    """模型连接测试响应。"""

    ok: bool
    message: str = ""
