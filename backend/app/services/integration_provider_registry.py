from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IntegrationCredentialField:
    key: str
    label: str
    secret: bool = True
    required: bool = True
    placeholder: str = ""


@dataclass(frozen=True)
class IntegrationProviderSpec:
    provider: str
    authorization_mode: str
    credential_fields: tuple[IntegrationCredentialField, ...]
    summary: str
    setup_steps: tuple[str, ...]
    runtime_ready: bool = False
    runtime_kind: str = "configuration_only"


def _field(
    key: str,
    label: str,
    *,
    secret: bool = True,
    placeholder: str = "",
) -> IntegrationCredentialField:
    return IntegrationCredentialField(
        key=key,
        label=label,
        secret=secret,
        placeholder=placeholder,
    )


PROVIDER_SPECS: dict[str, IntegrationProviderSpec] = {
    "gmail": IntegrationProviderSpec(
        provider="gmail",
        authorization_mode="user_oauth",
        credential_fields=(
            _field("clientId", "OAuth Client ID", secret=False),
            _field("clientSecret", "OAuth Client Secret"),
        ),
        summary="配置 Google OAuth Web 应用后，由用户跳转 Google 完成授权；系统不接收 Google 账号密码。",
        setup_steps=(
            "在 Google Cloud 创建 OAuth Web 应用并启用 Gmail API",
            "登记本页显示的 OAuth 回调地址",
            "保存应用凭据后，通过 Google 授权页连接个人账号",
        ),
        runtime_ready=True,
        runtime_kind="native_connector",
    ),
    "feishu": IntegrationProviderSpec(
        provider="feishu",
        authorization_mode="workspace_app",
        credential_fields=(
            _field("appId", "App ID", secret=False),
            _field("appSecret", "App Secret"),
        ),
        summary="配置飞书企业自建应用，由工作区管理员建立共享连接。",
        setup_steps=(
            "在飞书开放平台创建企业自建应用",
            "开启所需权限并发布应用",
            "保存 App ID/Secret 后连接工作区并执行只读验收",
        ),
        runtime_ready=True,
        runtime_kind="native_connector",
    ),
    "dingtalk": IntegrationProviderSpec(
        provider="dingtalk",
        authorization_mode="workspace_app",
        credential_fields=(
            _field("appKey", "AppKey", secret=False),
            _field("appSecret", "AppSecret"),
        ),
        summary="配置钉钉企业内部应用，由工作区管理员建立共享连接。",
        setup_steps=(
            "在钉钉开放平台创建企业内部应用",
            "配置机器人、待办等权限并发布应用",
            "保存 AppKey/AppSecret 后连接工作区并执行只读验收",
        ),
        runtime_ready=True,
        runtime_kind="native_connector",
    ),
    "wecom": IntegrationProviderSpec(
        provider="wecom",
        authorization_mode="webhook",
        credential_fields=(_field("webhookKey", "群机器人 Webhook Key"),),
        summary="保存企业微信群机器人 Webhook Key；当前完成安全配置，运行动作等待 MCP/Connector 接入。",
        setup_steps=(
            "在企业微信群添加群机器人",
            "复制 Webhook URL 中的 key",
            "保存后等待运行连接接入",
        ),
    ),
    "wechat": IntegrationProviderSpec(
        provider="wechat",
        authorization_mode="webhook",
        credential_fields=(
            _field("appId", "App ID", secret=False),
            _field("token", "回调 Token"),
            _field("encodingAesKey", "EncodingAESKey"),
        ),
        summary="保存微信机器人回调校验凭据；当前完成安全配置，消息运行链路等待 MCP/Connector 接入。",
        setup_steps=(
            "创建微信机器人或测试号",
            "配置回调 Token 与 EncodingAESKey",
            "保存后等待回调运行链路接入",
        ),
    ),
    "outlook": IntegrationProviderSpec(
        provider="outlook",
        authorization_mode="user_oauth",
        credential_fields=(
            _field("tenantId", "Tenant ID", secret=False),
            _field("clientId", "Application (Client) ID", secret=False),
            _field("clientSecret", "Client Secret"),
        ),
        summary="保存 Microsoft Entra OAuth 应用配置；用户应通过 Microsoft 登录授权，不能填写邮箱密码。",
        setup_steps=(
            "在 Microsoft Entra 注册 Web 应用",
            "配置 Microsoft Graph 邮件委托权限和回调地址",
            "保存租户、Client ID 和 Secret；运行授权等待 MCP/Connector 接入",
        ),
    ),
    "github": IntegrationProviderSpec(
        provider="github",
        authorization_mode="api_key",
        credential_fields=(_field("personalAccessToken", "Fine-grained Personal Access Token"),),
        summary="保存最小权限 GitHub Token；不要填写 GitHub 登录密码。运行动作等待 MCP/Connector 接入。",
        setup_steps=(
            "创建 Fine-grained Token",
            "只授权所需仓库和只读权限",
            "保存后等待运行连接接入",
        ),
    ),
    "slack": IntegrationProviderSpec(
        provider="slack",
        authorization_mode="user_oauth",
        credential_fields=(
            _field("clientId", "Slack Client ID", secret=False),
            _field("clientSecret", "Slack Client Secret"),
            _field("signingSecret", "Signing Secret"),
        ),
        summary="保存 Slack App OAuth 配置；用户应通过 Slack 安装授权，不能填写账号密码。",
        setup_steps=(
            "创建 Slack App",
            "配置 OAuth Scopes、Redirect URL 和 Signing Secret",
            "保存后等待 MCP/Connector 授权接入",
        ),
    ),
    "notion": IntegrationProviderSpec(
        provider="notion",
        authorization_mode="api_key",
        credential_fields=(_field("integrationToken", "Internal Integration Token"),),
        summary="保存 Notion Integration Token；页面仍需在 Notion 中显式共享给 Integration。",
        setup_steps=(
            "创建 Notion Internal Integration",
            "将目标页面或数据库共享给 Integration",
            "保存 Token 后等待运行连接接入",
        ),
    ),
    "google-calendar": IntegrationProviderSpec(
        provider="google-calendar",
        authorization_mode="user_oauth",
        credential_fields=(
            _field("clientId", "OAuth Client ID", secret=False),
            _field("clientSecret", "OAuth Client Secret"),
        ),
        summary="配置 Google OAuth Web 应用后，由用户通过 Google 授权页连接个人日历；系统不接收 Google 账号密码。",
        setup_steps=(
            "在 Google Cloud 启用 Calendar API",
            "创建 OAuth Web 应用并登记本页显示的回调地址",
            "保存应用凭据后，通过 Google 授权页连接个人日历",
        ),
        runtime_ready=True,
        runtime_kind="native_connector",
    ),
    "microsoft-teams": IntegrationProviderSpec(
        provider="microsoft-teams",
        authorization_mode="user_oauth",
        credential_fields=(
            _field("tenantId", "Tenant ID", secret=False),
            _field("clientId", "Application (Client) ID", secret=False),
            _field("clientSecret", "Client Secret"),
        ),
        summary="保存 Microsoft Entra OAuth 应用配置；用户通过 Microsoft 登录授权，不填写 Teams 密码。",
        setup_steps=(
            "在 Microsoft Entra 注册 Web 应用",
            "配置 Microsoft Graph Teams 委托权限",
            "保存后等待 MCP/Connector 授权接入",
        ),
    ),
}

PROVIDER_IDS = tuple(PROVIDER_SPECS)
NATIVE_CONNECTOR_PROVIDERS = frozenset(provider for provider, spec in PROVIDER_SPECS.items() if spec.runtime_ready)


def get_provider_spec(provider: str) -> IntegrationProviderSpec | None:
    return PROVIDER_SPECS.get(provider.strip().casefold())
