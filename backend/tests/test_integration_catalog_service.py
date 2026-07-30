from app.services.integration_catalog_service import list_catalog_items


def test_catalog_items_support_keyword_search() -> None:
    items = list_catalog_items(query="邮件")

    assert [item.id for item in items] == ["gmail"]


def test_catalog_items_support_category_and_source_filters() -> None:
    items = list_catalog_items(category="协作办公", source="official")

    assert {item.id for item in items} == {"dingtalk", "feishu"}


def test_catalog_items_returns_no_match_for_unknown_filter() -> None:
    assert list_catalog_items(category="不存在") == []
