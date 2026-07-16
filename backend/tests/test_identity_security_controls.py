import pytest
from fastapi import HTTPException

from app.api.v1.identity import require_csrf_token
from app.services import identity_service


def test_capabilities_follow_fixed_roles() -> None:
    owner = identity_service.capabilities_for_role("owner")
    editor = identity_service.capabilities_for_role("editor")
    viewer = identity_service.capabilities_for_role("viewer")

    assert owner["workspace.member.manage"] is True
    assert owner["audit.read"] is True
    assert editor["workflow.edit"] is True
    assert editor["workspace.member.manage"] is False
    assert viewer["file.read"] is True
    assert viewer["file.write"] is False


@pytest.mark.asyncio
async def test_csrf_allows_matching_double_submit_token() -> None:
    await require_csrf_token(authorization=None, csrf_header="token-123", csrf_cookie="token-123")


@pytest.mark.asyncio
async def test_csrf_rejects_missing_or_mismatched_cookie_token() -> None:
    with pytest.raises(HTTPException) as missing:
        await require_csrf_token(authorization=None, csrf_header=None, csrf_cookie="token-123")
    assert missing.value.status_code == 403

    with pytest.raises(HTTPException) as mismatch:
        await require_csrf_token(authorization=None, csrf_header="token-123", csrf_cookie="other")
    assert mismatch.value.status_code == 403


@pytest.mark.asyncio
async def test_csrf_skips_bearer_api_clients() -> None:
    await require_csrf_token(authorization="Bearer api-token", csrf_header=None, csrf_cookie=None)


def test_login_limiter_blocks_repeated_failures_and_resets_after_success() -> None:
    email, ip = "rate-limit@example.com", "203.0.113.18"
    identity_service.clear_login_failures(email, ip)
    for _ in range(identity_service.LOGIN_FAILURE_LIMIT):
        identity_service.record_login_failure(email, ip)

    with pytest.raises(HTTPException) as blocked:
        identity_service.ensure_login_allowed(email, ip)
    assert blocked.value.status_code == 429

    identity_service.clear_login_failures(email, ip)
    identity_service.ensure_login_allowed(email, ip)
