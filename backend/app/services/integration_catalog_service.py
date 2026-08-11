from __future__ import annotations

from dataclasses import dataclass

from app.schemas.integration_catalog import CatalogSource, IntegrationCatalogItem


@dataclass(frozen=True)
class IntegrationCatalogRelease:
    """Immutable security-relevant metadata for one catalog release."""

    version: str
    actions: frozenset[str] = frozenset()
    permissions: frozenset[str] = frozenset()
    data_classifications: frozenset[str] = frozenset()
    release_notes: tuple[str, ...] = ()


_CATALOG_ITEMS = (
    IntegrationCatalogItem(
        id="gmail",
        version="1.0.0",
        name="Gmail",
        publisher="Google",
        description="在获得明确授权后，搜索、读取、创建草稿和发送 Gmail 邮件。",
        category="邮件与协作",
        source="official",
        iconKey="mail",
        componentTypes=["connector"],
        actionCount=4,
        availability="available",
        runtimeReady=True,
        riskLevel="external",
        tags=["生产力", "邮件"],
        installCount=0,
        requirements=["Google OAuth 客户端", "已启用 Gmail API"],
        features=["搜索邮件", "读取邮件详情", "创建草稿", "发送邮件"],
        setupSteps=["创建 Google OAuth 客户端", "配置 OAuth 回调地址", "安装并完成授权"],
    ),
    IntegrationCatalogItem(
        id="feishu",
        version="1.0.0",
        name="飞书",
        publisher="飞书开放平台",
        description="连接工作区企业应用，支持消息、多维表格和文档读取等受控动作。",
        category="协作办公",
        source="official",
        iconKey="messages-square",
        componentTypes=["connector"],
        actionCount=5,
        availability="available",
        runtimeReady=True,
        riskLevel="external",
        tags=["协作", "企业应用"],
        requirements=["飞书企业自建应用", "租户应用权限"],
        features=["发送消息", "读取和维护多维表格", "读取文档"],
        setupSteps=["创建飞书企业应用", "配置应用权限", "保存 App ID 和 Secret 并连接工作区"],
    ),
    IntegrationCatalogItem(
        id="dingtalk",
        version="1.0.0",
        name="钉钉",
        publisher="钉钉开放平台",
        description="连接工作区企业应用，提供群消息通知和待办等受控动作。",
        category="协作办公",
        source="official",
        iconKey="calendar-days",
        componentTypes=["connector"],
        actionCount=2,
        availability="available",
        runtimeReady=True,
        riskLevel="external",
        tags=["生产力", "协作"],
        installCount=0,
        requirements=["钉钉企业应用", "Access Token 和 API Secret"],
        features=["发送群机器人消息", "创建待办", "在 Agent 和工作流中调用"],
        setupSteps=["创建钉钉企业应用", "配置应用凭据", "安装并完成工作区连接"],
    ),
    IntegrationCatalogItem(
        id="wecom",
        version="0.0.10",
        name="企业微信",
        publisher="企业微信开放平台",
        description="通过群机器人向企业微信群发送受控通知。",
        category="即时通讯",
        source="official",
        iconKey="messages-square",
        componentTypes=["mcp"],
        actionCount=1,
        availability="available",
        riskLevel="external",
        tags=["社交", "生产力"],
        installCount=0,
        requirements=["企业微信群机器人 Webhook Key"],
        features=["发送群消息", "在 Agent 和工作流中调用"],
        setupSteps=["创建企业微信群机器人", "复制 Webhook Key", "安装并配置插件"],
    ),
    IntegrationCatalogItem(
        id="wechat",
        version="0.1.0",
        name="微信",
        publisher="微信机器人生态",
        description="通过可配置的机器人插件接收微信消息，并返回到当前工作区。",
        category="即时通讯",
        source="official",
        iconKey="message-circle",
        componentTypes=["mcp", "skill"],
        actionCount=2,
        availability="available",
        riskLevel="external",
        tags=["社交", "机器人"],
        requirements=["微信机器人凭据", "公网回调地址"],
        features=["接收消息", "向当前工作区返回消息"],
        setupSteps=["创建微信机器人", "配置回调校验", "安装并绑定插件"],
    ),
    IntegrationCatalogItem(
        id="outlook",
        version="1.0.0",
        name="Outlook",
        publisher="Microsoft",
        description="通过 Microsoft Graph OAuth 读取、搜索、创建草稿和发送 Outlook 邮件。",
        category="邮件与协作",
        source="official",
        iconKey="mail",
        componentTypes=["connector"],
        actionCount=4,
        availability="available",
        runtimeReady=True,
        riskLevel="external",
        tags=["生产力", "邮件"],
        installCount=0,
        requirements=["Microsoft Entra 应用", "Microsoft Graph 邮件委托权限"],
        features=["搜索邮件", "读取纯文本正文", "创建草稿", "发送审批邮件"],
        setupSteps=["创建 Entra 应用", "配置 Graph 委托权限", "安装并完成授权"],
    ),
    IntegrationCatalogItem(
        id="github",
        version="1.0.0",
        name="GitHub",
        publisher="GitHub",
        description="通过 GitHub OAuth 连接官方远程 MCP，读取仓库、文件和 Issue 上下文。",
        category="开发工具",
        source="official",
        iconKey="book-open-text",
        componentTypes=["mcp"],
        actionCount=4,
        availability="available",
        runtimeReady=True,
        riskLevel="read",
        tags=["工具", "开发", "MCP"],
        installCount=0,
        requirements=["GitHub OAuth App", "GitHub Remote MCP 可访问"],
        features=["读取当前用户", "搜索仓库", "读取文件", "列出 Issue"],
        setupSteps=["创建 GitHub OAuth App", "登记回调地址", "安装并通过 GitHub 官方页面授权"],
    ),
    IntegrationCatalogItem(
        id="slack",
        version="0.1.0",
        name="Slack",
        publisher="千智认证",
        description="将 Slack 频道和消息接入 Agent 工作流，并通过动作权限控制外发。",
        category="即时通讯",
        source="official",
        iconKey="messages-square",
        componentTypes=["connector"],
        actionCount=3,
        availability="available",
        riskLevel="external",
        tags=["生产力", "协作"],
        requirements=["Slack App 和 OAuth Scope"],
        features=["搜索消息", "读取频道上下文", "发送需审批的消息"],
        setupSteps=["创建 Slack App", "配置 OAuth Scope", "授权工作区"],
    ),
    IntegrationCatalogItem(
        id="notion",
        version="1.0.0",
        name="Notion",
        publisher="Notion",
        description="通过 Notion 官方托管 MCP 搜索和读取已授权的页面、数据库及数据源。",
        category="知识与协作",
        source="official",
        iconKey="book-open-text",
        componentTypes=["mcp"],
        actionCount=3,
        availability="available",
        runtimeReady=True,
        riskLevel="read",
        tags=["知识库", "MCP", "OAuth"],
        requirements=["Notion 官方托管 MCP 可访问", "用户完成 OAuth 授权"],
        features=["读取当前工作区身份", "搜索工作区", "读取页面或数据源"],
        setupSteps=["安装插件", "通过 Notion 官方页面授权", "启用需要的只读动作"],
    ),
    IntegrationCatalogItem(
        id="google-calendar",
        version="1.0.0",
        name="Google 日历",
        publisher="Google",
        description="读取日程、查询空闲时间并创建或更新经过审批的会议安排。",
        category="日程与协作",
        source="official",
        iconKey="calendar-days",
        componentTypes=["connector"],
        actionCount=4,
        availability="available",
        runtimeReady=True,
        riskLevel="external",
        tags=["日历", "生产力"],
        requirements=["Google OAuth 客户端", "已启用 Calendar API"],
        features=["查询日程", "查询空闲时间", "创建会议", "更新会议"],
        setupSteps=["创建 Google OAuth Web 客户端", "配置 Calendar Scope 与回调地址", "安装并完成个人授权"],
    ),
    IntegrationCatalogItem(
        id="microsoft-teams",
        version="0.1.0",
        name="Microsoft Teams",
        publisher="千智认证",
        description="读取 Teams 会话并发送经过审批的团队消息。",
        category="即时通讯",
        source="official",
        iconKey="messages-square",
        componentTypes=["connector"],
        actionCount=3,
        availability="available",
        riskLevel="external",
        tags=["企业协作", "生产力"],
        requirements=["Microsoft Entra 应用", "Microsoft Graph Teams 权限"],
        features=["读取会话", "查询团队", "发送审批消息"],
        setupSteps=["创建 Entra 应用", "配置 Teams Graph 权限", "授权租户"],
    ),
)


def list_catalog_items(
    *, query: str = "", category: str = "", source: CatalogSource | None = None
) -> list[IntegrationCatalogItem]:
    normalized_query = query.casefold().strip()
    normalized_category = category.strip()
    items: list[IntegrationCatalogItem] = []
    for item in _CATALOG_ITEMS:
        if normalized_category and item.category != normalized_category:
            continue
        if source and item.source != source:
            continue
        if normalized_query:
            searchable = " ".join((item.name, item.publisher, item.description, item.category, *item.tags)).casefold()
            if normalized_query not in searchable:
                continue
        items.append(item)
    return items


def get_catalog_item(plugin_id: str) -> IntegrationCatalogItem | None:
    normalized_plugin_id = plugin_id.strip().casefold()
    return next((item for item in _CATALOG_ITEMS if item.id == normalized_plugin_id), None)


_CURRENT_RELEASES: dict[str, IntegrationCatalogRelease] = {
    "gmail": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset(
            {
                "gmail.search_messages",
                "gmail.read_message",
                "gmail.create_draft",
                "gmail.send_message",
            }
        ),
        permissions=frozenset(
            {
                "https://www.googleapis.com/auth/gmail.readonly",
                "https://www.googleapis.com/auth/gmail.compose",
                "https://www.googleapis.com/auth/gmail.send",
            }
        ),
        data_classifications=frozenset({"email_metadata", "email_body", "external_recipient"}),
        release_notes=("Stable Gmail search, read, draft, and send actions.",),
    ),
    "feishu": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset(
            {
                "feishu.send_message",
                "feishu.bitable.list_records",
                "feishu.bitable.create_record",
                "feishu.bitable.update_record",
                "feishu.docs.read",
            }
        ),
        permissions=frozenset({"tenant_access_token", "message", "bitable", "document_read"}),
        data_classifications=frozenset({"workspace_message", "bitable_record", "document_content"}),
        release_notes=("Stable Feishu messaging, Bitable, and document actions.",),
    ),
    "dingtalk": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset({"dingtalk.send_group_message", "dingtalk.create_todo"}),
        permissions=frozenset({"tenant_access_token", "robot_message", "todo_write"}),
        data_classifications=frozenset({"group_message", "todo_content", "external_recipient"}),
        release_notes=("Stable DingTalk group message and todo actions.",),
    ),
    "outlook": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset(
            {
                "outlook.search_messages",
                "outlook.read_message",
                "outlook.create_draft",
                "outlook.send_message",
            }
        ),
        permissions=frozenset(
            {
                "offline_access",
                "https://graph.microsoft.com/Mail.Read",
                "https://graph.microsoft.com/Mail.ReadWrite",
                "https://graph.microsoft.com/Mail.Send",
            }
        ),
        data_classifications=frozenset({"email_metadata", "email_body", "external_recipient"}),
        release_notes=("Stable Outlook search, read, draft, and send actions through Microsoft Graph.",),
    ),
    "github": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset(
            {
                "github.get_me",
                "github.search_repositories",
                "github.get_file_contents",
                "github.list_issues",
            }
        ),
        permissions=frozenset({"repo", "read:user"}),
        data_classifications=frozenset({"repository_metadata", "repository_content", "issue_metadata"}),
        release_notes=("GitHub OAuth with an allowlisted read-only remote MCP toolset.",),
    ),
    "notion": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset({"notion.get_self", "notion.search", "notion.fetch"}),
        permissions=frozenset({"notion_mcp_user_oauth"}),
        data_classifications=frozenset({"workspace_identity", "workspace_search", "page_content"}),
        release_notes=("Official hosted Notion MCP with a managed read-only allowlist.",),
    ),
    "google-calendar": IntegrationCatalogRelease(
        version="1.0.0",
        actions=frozenset(
            {
                "google-calendar.list_events",
                "google-calendar.find_free_time",
                "google-calendar.create_event",
                "google-calendar.update_event",
            }
        ),
        permissions=frozenset(
            {
                "https://www.googleapis.com/auth/calendar.readonly",
                "https://www.googleapis.com/auth/calendar.events",
            }
        ),
        data_classifications=frozenset({"calendar_metadata", "calendar_event_content", "external_attendee"}),
        release_notes=("Stable Google Calendar read, availability, create, and update actions.",),
    ),
}

# Prior manifests remain immutable after the catalog advances. Upgrade review
# compares snapshots instead of guessing from the current implementation.
_RELEASE_HISTORY: dict[tuple[str, str], IntegrationCatalogRelease] = {
    ("gmail", "0.9.0"): IntegrationCatalogRelease(
        version="0.9.0",
        actions=frozenset({"gmail.search_messages", "gmail.read_message"}),
        permissions=frozenset({"https://www.googleapis.com/auth/gmail.readonly"}),
        data_classifications=frozenset({"email_metadata", "email_body"}),
        release_notes=("Gmail read-only preview.",),
    ),
    ("feishu", "0.9.0"): IntegrationCatalogRelease(
        version="0.9.0",
        actions=frozenset({"feishu.send_message", "feishu.docs.read"}),
        permissions=frozenset({"tenant_access_token", "message", "document_read"}),
        data_classifications=frozenset({"workspace_message", "document_content"}),
        release_notes=("Feishu messaging and document preview.",),
    ),
    ("dingtalk", "0.9.0"): IntegrationCatalogRelease(
        version="0.9.0",
        actions=frozenset({"dingtalk.send_group_message"}),
        permissions=frozenset({"tenant_access_token", "robot_message"}),
        data_classifications=frozenset({"group_message", "external_recipient"}),
        release_notes=("DingTalk group message preview.",),
    ),
    ("outlook", "0.2.6"): IntegrationCatalogRelease(
        version="0.2.6",
        release_notes=("Configuration-only Outlook catalog preview.",),
    ),
    ("github", "0.3.7"): IntegrationCatalogRelease(
        version="0.3.7",
        release_notes=("Configuration-only GitHub token catalog preview.",),
    ),
    ("notion", "0.1.0"): IntegrationCatalogRelease(
        version="0.1.0",
        release_notes=("Configuration-only Notion integration-token preview.",),
    ),
    ("google-calendar", "0.1.0"): IntegrationCatalogRelease(
        version="0.1.0",
        release_notes=("Configuration-only Google Calendar catalog preview.",),
    ),
}


def list_catalog_releases(plugin_id: str) -> list[IntegrationCatalogRelease]:
    """Return immutable archived release metadata, newest first."""
    normalized = plugin_id.strip().casefold()
    releases = [
        release for (release_plugin_id, _), release in _RELEASE_HISTORY.items() if release_plugin_id == normalized
    ]
    current = _CURRENT_RELEASES.get(normalized)
    if current is None:
        item = get_catalog_item(normalized)
        if item is not None:
            current = IntegrationCatalogRelease(
                version=item.version,
                release_notes=(f"{item.name} {item.version} catalog release.",),
            )
    if current is not None and all(release.version != current.version for release in releases):
        releases.append(current)
    return sorted(releases, key=lambda release: tuple(int(part) for part in release.version.split(".")), reverse=True)


def list_all_catalog_releases() -> list[tuple[str, IntegrationCatalogRelease]]:
    return [(item.id, release) for item in _CATALOG_ITEMS for release in list_catalog_releases(item.id)]


def get_catalog_release(plugin_id: str, version: str) -> IntegrationCatalogRelease | None:
    normalized_plugin_id = plugin_id.strip().casefold()
    normalized_version = version.strip()
    current = _CURRENT_RELEASES.get(normalized_plugin_id)
    if current and current.version == normalized_version:
        return current
    historical = _RELEASE_HISTORY.get((normalized_plugin_id, normalized_version))
    if historical is not None:
        return historical
    item = get_catalog_item(normalized_plugin_id)
    if item is not None and item.version == normalized_version:
        return IntegrationCatalogRelease(
            version=item.version,
            release_notes=(f"{item.name} {item.version} catalog release.",),
        )
    return None


def get_current_catalog_release(plugin_id: str) -> IntegrationCatalogRelease | None:
    item = get_catalog_item(plugin_id)
    if item is None:
        return None
    release = get_catalog_release(item.id, item.version)
    if release is not None:
        return release
    return IntegrationCatalogRelease(
        version=item.version, release_notes=(f"{item.name} {item.version} catalog release.",)
    )


def catalog_has_update(plugin_id: str, installed_version: str) -> bool:
    item = get_catalog_item(plugin_id)
    if item is None:
        return False
    try:
        installed = tuple(int(part) for part in installed_version.split("."))
        available = tuple(int(part) for part in item.version.split("."))
    except ValueError:
        return item.version != installed_version
    return len(installed) == 3 and len(available) == 3 and available > installed


def list_catalog_categories() -> list[str]:
    return sorted({item.category for item in _CATALOG_ITEMS})


def list_catalog_sources() -> list[CatalogSource]:
    return sorted({item.source for item in _CATALOG_ITEMS})
