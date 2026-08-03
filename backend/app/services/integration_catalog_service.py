from __future__ import annotations

from app.schemas.integration_catalog import CatalogSource, IntegrationCatalogItem

_CATALOG_ITEMS = (
    IntegrationCatalogItem(
        id="gmail", version="1.0.0", name="Gmail", publisher="Google",
        description="在获得明确授权后，搜索、读取、创建草稿和发送 Gmail 邮件。",
        category="邮件与协作", source="official", iconKey="mail", componentTypes=["connector"],
        actionCount=4, availability="available", riskLevel="external",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/dify-gmail",
        tags=["生产力", "邮件"], installCount=10614,
        requirements=["Google OAuth 客户端", "已启用 Gmail API"],
        features=["搜索邮件", "读取邮件详情", "创建草稿", "发送邮件"],
        setupSteps=["创建 Google OAuth 客户端", "配置 OAuth 回调地址", "安装并完成授权"],
    ),
    IntegrationCatalogItem(
        id="feishu", version="1.0.0", name="飞书", publisher="飞书开放平台",
        description="连接工作区企业应用，支持消息、多维表格和文档读取等受控动作。",
        category="协作办公", source="official", iconKey="messages-square", componentTypes=["connector"],
        actionCount=5, availability="available", riskLevel="external",
        tags=["协作", "企业应用"], requirements=["飞书企业自建应用", "租户应用权限"],
        features=["发送消息", "读取和维护多维表格", "读取文档"],
        setupSteps=["创建飞书企业应用", "配置应用权限", "保存 App ID 和 Secret 并连接工作区"],
    ),
    IntegrationCatalogItem(
        id="dingtalk", version="1.0.0", name="钉钉", publisher="钉钉开放平台",
        description="连接工作区企业应用，提供群消息通知和待办等受控动作。",
        category="协作办公", source="official", iconKey="calendar-days", componentTypes=["connector"],
        actionCount=2, availability="available", riskLevel="external",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/dingtalk",
        tags=["生产力", "协作"], installCount=128873,
        requirements=["钉钉企业应用", "Access Token 和 API Secret"],
        features=["发送群机器人消息", "创建待办", "在 Agent 和工作流中调用"],
        setupSteps=["创建钉钉企业应用", "配置应用凭据", "安装并完成工作区连接"],
    ),
    IntegrationCatalogItem(
        id="wecom", version="0.0.10", name="企业微信", publisher="Langgenius / Dify",
        description="通过群机器人向企业微信群发送受控通知。",
        category="即时通讯", source="verified", iconKey="messages-square", componentTypes=["mcp"],
        actionCount=1, availability="available", riskLevel="external",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/wecom",
        tags=["社交", "生产力"], installCount=121368,
        requirements=["企业微信群机器人 Webhook Key"],
        features=["发送群消息", "在 Agent 和工作流中调用"],
        setupSteps=["创建企业微信群机器人", "复制 Webhook Key", "安装并配置插件"],
    ),
    IntegrationCatalogItem(
        id="wechat", version="0.1.0", name="微信", publisher="Bikeread / Dify",
        description="通过可配置的机器人插件接收微信消息，并回复到 Dify 应用。",
        category="即时通讯", source="verified", iconKey="message-circle", componentTypes=["mcp", "skill"],
        actionCount=2, availability="available", riskLevel="external",
        detailUrl="https://marketplace.dify.ai/plugin/bikeread/dify_wechat_plugin",
        tags=["社交", "机器人"], requirements=["微信机器人凭据", "公网回调地址"],
        features=["接收消息", "通过 Dify 应用回复"],
        setupSteps=["创建微信机器人", "配置回调校验", "安装并绑定插件"],
    ),
    IntegrationCatalogItem(
        id="outlook", version="0.2.6", name="Outlook", publisher="Langgenius / Dify",
        description="通过 Microsoft Graph OAuth 读取、搜索、创建草稿和发送 Outlook 邮件。",
        category="邮件与协作", source="verified", iconKey="mail", componentTypes=["connector"],
        actionCount=8, availability="available", riskLevel="external",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/outlook",
        tags=["生产力", "邮件"], installCount=13658,
        requirements=["Microsoft Entra 应用", "Microsoft Graph 邮件委托权限"],
        features=["列出邮件", "读取邮件", "创建和发送草稿", "为草稿添加附件"],
        setupSteps=["创建 Entra 应用", "配置 Graph 委托权限", "安装并完成授权"],
    ),
    IntegrationCatalogItem(
        id="github", version="0.3.7", name="GitHub", publisher="Langgenius / Dify",
        description="搜索代码仓库并读取开发协作上下文。",
        category="开发工具", source="verified", iconKey="book-open-text", componentTypes=["mcp"],
        actionCount=4, availability="available", riskLevel="read",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/github",
        tags=["工具", "开发"], installCount=150159,
        requirements=["GitHub API Key 或 OAuth Token"],
        features=["搜索代码仓库", "读取仓库元数据", "在 Agent 和工作流中调用"],
        setupSteps=["创建 GitHub Token", "安装插件", "将 Token 保存在服务端凭据仓库"],
    ),
    IntegrationCatalogItem(
        id="slack", version="0.1.0", name="Slack", publisher="千智认证",
        description="将 Slack 频道和消息接入 Agent 工作流，并通过动作权限控制外发。",
        category="即时通讯", source="verified", iconKey="messages-square", componentTypes=["connector"],
        actionCount=3, availability="planned", riskLevel="external",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/slack",
        tags=["生产力", "协作"], requirements=["Slack App 和 OAuth Scope"],
        features=["搜索消息", "读取频道上下文", "发送需审批的消息"],
        setupSteps=["创建 Slack App", "配置 OAuth Scope", "授权工作区"],
    ),
    IntegrationCatalogItem(
        id="notion", version="0.1.0", name="Notion", publisher="千智认证",
        description="搜索和读取 Notion 页面、数据库，作为 Agent 的知识上下文。",
        category="知识与协作", source="verified", iconKey="book-open-text", componentTypes=["connector"],
        actionCount=3, availability="planned", riskLevel="read",
        detailUrl="https://marketplace.dify.ai/plugin/langgenius/notion",
        tags=["知识库", "生产力"], requirements=["Notion Integration Token", "已共享页面或数据库"],
        features=["搜索页面", "读取页面内容", "读取数据库记录"],
        setupSteps=["创建 Notion Integration", "共享目标页面", "授权工作区"],
    ),
    IntegrationCatalogItem(
        id="google-calendar", version="0.1.0", name="Google 日历", publisher="千智认证",
        description="读取日程、查询空闲时间并创建经过审批的会议安排。",
        category="日程与协作", source="verified", iconKey="calendar-days", componentTypes=["connector"],
        actionCount=4, availability="planned", riskLevel="external",
        tags=["日历", "生产力"], requirements=["Google OAuth 客户端", "Calendar API 权限"],
        features=["查询日程", "查询空闲时间", "创建会议", "更新会议"],
        setupSteps=["创建 Google OAuth 客户端", "配置 Calendar Scope", "授权工作区"],
    ),
    IntegrationCatalogItem(
        id="microsoft-teams", version="0.1.0", name="Microsoft Teams", publisher="千智认证",
        description="读取 Teams 会话并发送经过审批的团队消息。",
        category="即时通讯", source="verified", iconKey="messages-square", componentTypes=["connector"],
        actionCount=3, availability="planned", riskLevel="external",
        tags=["企业协作", "生产力"], requirements=["Microsoft Entra 应用", "Microsoft Graph Teams 权限"],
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


def list_catalog_categories() -> list[str]:
    return sorted({item.category for item in _CATALOG_ITEMS})


def list_catalog_sources() -> list[CatalogSource]:
    return sorted({item.source for item in _CATALOG_ITEMS})
