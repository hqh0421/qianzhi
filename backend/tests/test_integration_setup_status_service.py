from app.services.integration_setup_status_service import IntegrationSetupStatusService


def test_setup_status_prioritizes_installation_and_configuration_gates() -> None:
    status = IntegrationSetupStatusService._status

    assert (
        status(
            installed=False,
            enabled=False,
            is_connector=True,
            configured=False,
            active_count=0,
            reauth_count=0,
        )
        == "not_installed"
    )
    assert (
        status(
            installed=True,
            enabled=True,
            is_connector=True,
            configured=False,
            active_count=0,
            reauth_count=0,
        )
        == "needs_configuration"
    )


def test_setup_status_distinguishes_connection_health() -> None:
    status = IntegrationSetupStatusService._status

    assert (
        status(
            installed=True,
            enabled=True,
            is_connector=True,
            configured=True,
            active_count=0,
            reauth_count=0,
        )
        == "needs_connection"
    )
    assert (
        status(
            installed=True,
            enabled=True,
            is_connector=True,
            configured=True,
            active_count=0,
            reauth_count=1,
        )
        == "reauth_required"
    )
    assert (
        status(
            installed=True,
            enabled=True,
            is_connector=True,
            configured=True,
            active_count=1,
            reauth_count=0,
        )
        == "connected"
    )


def test_setup_status_marks_configuration_only_plugins_without_claiming_runtime_readiness() -> None:
    status = IntegrationSetupStatusService._status

    assert (
        status(
            installed=True,
            enabled=True,
            is_connector=False,
            configured=False,
            active_count=0,
            reauth_count=0,
        )
        == "needs_configuration"
    )
    assert (
        status(
            installed=True,
            enabled=True,
            is_connector=False,
            configured=True,
            active_count=0,
            reauth_count=0,
        )
        == "configuration_saved"
    )
