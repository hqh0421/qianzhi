import base64
import binascii
import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12, max_length=256)
    name: str = Field(min_length=1, max_length=120)
    workspace_name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class UpdateProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    avatar: str | None = Field(default=None, max_length=700_000)

    @field_validator("avatar")
    @classmethod
    def validate_avatar(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        matched = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", value)
        if not matched:
            raise ValueError("头像仅支持 PNG、JPEG 或 WebP 图片")
        try:
            content = base64.b64decode(matched.group(2), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("头像图片编码无效") from exc
        if not content or len(content) > 512 * 1024:
            raise ValueError("头像图片不得超过 512KB")
        return value


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class AddWorkspaceMemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: str = Field(default="member", pattern="^(admin|editor|member|viewer)$")


class UpdateWorkspaceMemberRequest(BaseModel):
    role: str = Field(pattern="^(admin|editor|member|viewer)$")


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=512)


class OidcCallbackRequest(BaseModel):
    """统一登录回调（P25 试点）：授权码 + 前端生成的 PKCE verifier。"""
    code: str = Field(min_length=1, max_length=512)
    code_verifier: str = Field(min_length=43, max_length=256)
    redirect_uri: str | None = Field(default=None, max_length=256)


class OidcBindRequest(BaseModel):
    """绑定确认：本地账号密码校验通过后才落 casdoor_sub（防账号接管）。"""
    ticket: str = Field(min_length=6, max_length=128)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    new_password: str = Field(min_length=12, max_length=256)


class CreateInvitationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: str = Field(default="member", pattern="^(admin|editor|member|viewer)$")


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    avatar: str | None = None
    is_active: bool
    # 前端据此决定是否显示平台运营专属入口（RSI 优化面板），不直接暴露权限字段名
    is_platform_operator: bool = False
    created_at: datetime | None = None


class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    role: str


class WorkspaceCapabilitiesResponse(BaseModel):
    workspace_id: str
    role: str
    capabilities: dict[str, bool]


class AuditLogResponse(BaseModel):
    id: str
    workspace_id: str | None = None
    actor_id: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    metadata: dict = Field(default_factory=dict)
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    user: UserResponse
    workspaces: list[WorkspaceResponse]
