from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    """所有 Schema 的基类。"""

    model_config = ConfigDict(extra="forbid")


class SuccessResponse(BaseSchema):
    """通用成功响应。"""

    ok: bool = True
    message: str = "操作成功"
