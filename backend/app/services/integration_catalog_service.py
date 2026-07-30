from __future__ import annotations

from app.schemas.integration_catalog import CatalogSource, IntegrationCatalogItem

_CATALOG_ITEMS = (
    IntegrationCatalogItem(
        id="gmail",
        name="Gmail",
        publisher="Google",
        description="让 Agent 在获得明确授权后搜索邮件、创建草稿并发送邮件。",
        category="邮件与协作",
        source="official",
        iconKey="mail",
        componentTypes=["connector"],
        actionCount=4,
        availability="available",
        riskLevel="external",
    ),
    IntegrationCatalogItem(
        id="feishu",
        name="飞书",
        publisher="飞书开放平台",
        description="连接企业应用和个人账号，支持消息、多维表格与受控文档读取。",
        category="协作办公",
        source="official",
        iconKey="messages-square",
        componentTypes=["connector"],
        actionCount=5,
        availability="available",
        riskLevel="external",
    ),
    IntegrationCatalogItem(
        id="dingtalk",
        name="钉钉",
        publisher="钉钉开放平台",
        description="连接工作区企业应用，提供机器人通知和待办等受控动作。",
        category="协作办公",
        source="official",
        iconKey="calendar-days",
        componentTypes=["connector"],
        actionCount=2,
        availability="available",
        riskLevel="external",
    ),
)


def list_catalog_items(
    *,
    query: str = "",
    category: str = "",
    source: CatalogSource | None = None,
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
            searchable = " ".join((item.name, item.publisher, item.description, item.category)).casefold()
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
