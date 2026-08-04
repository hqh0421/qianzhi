from app.services.integration_catalog_service import list_catalog_items


def test_catalog_items_support_keyword_search() -> None:
    items = list_catalog_items(query="邮件")

    assert [item.id for item in items] == ["gmail", "outlook"]


def test_catalog_items_support_category_and_source_filters() -> None:
    items = list_catalog_items(category="协作办公", source="official")

    assert {item.id for item in items} == {"dingtalk", "feishu"}


def test_catalog_items_returns_no_match_for_unknown_filter() -> None:
    assert list_catalog_items(category="不存在") == []


def test_catalog_items_expose_the_installable_version() -> None:
    items = list_catalog_items()

    assert all(item.version for item in items)
    assert all("dify" not in item.detail_url.casefold() for item in items)
    assert all("dify" not in item.publisher.casefold() for item in items)
    assert all("dify" not in item.description.casefold() for item in items)


def test_catalog_contains_common_marketplace_plugins_with_detail_metadata() -> None:
    items = {item.id: item for item in list_catalog_items()}

    assert {"dingtalk", "wecom", "wechat", "outlook", "gmail"} <= items.keys()
    assert items["wecom"].features
    assert items["wechat"].setup_steps


def test_marketplace_catalog_has_eleven_installable_plugins_with_brand_metadata() -> None:
    items = list_catalog_items()

    assert len(items) == 11
    assert all(item.availability == "available" for item in items)
    assert all(item.icon_key for item in items)
