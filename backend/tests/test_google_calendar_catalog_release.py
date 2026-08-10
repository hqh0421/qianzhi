from app.services.integration_catalog_service import (
    get_catalog_item,
    get_catalog_release,
    get_current_catalog_release,
)


def test_calendar_1_0_release_requires_explicit_upgrade_from_configuration_preview() -> None:
    item = get_catalog_item("google-calendar")
    preview = get_catalog_release("google-calendar", "0.1.0")
    current = get_current_catalog_release("google-calendar")

    assert item is not None
    assert preview is not None
    assert current is not None
    assert item.version == "1.0.0"
    assert item.runtime_ready is True
    assert preview.actions == frozenset()
    assert current.actions == {
        "google-calendar.list_events",
        "google-calendar.find_free_time",
        "google-calendar.create_event",
        "google-calendar.update_event",
    }
    assert current.permissions - preview.permissions == {
        "https://www.googleapis.com/auth/calendar.readonly",
        "https://www.googleapis.com/auth/calendar.events",
    }
