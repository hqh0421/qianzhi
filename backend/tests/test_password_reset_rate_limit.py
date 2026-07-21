import unittest

from app.services import identity_service


class PasswordResetRateLimitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_enabled = identity_service.settings.auth_login_rate_limit_redis_enabled
        identity_service.settings.auth_login_rate_limit_redis_enabled = False
        identity_service._password_reset_requests.clear()

    def tearDown(self) -> None:
        identity_service.settings.auth_login_rate_limit_redis_enabled = self.previous_enabled
        identity_service._password_reset_requests.clear()

    def test_email_and_ip_window_allows_only_one_request(self) -> None:
        self.assertTrue(identity_service.ensure_password_reset_request_allowed("member@example.com", "203.0.113.7"))
        identity_service.record_password_reset_request("member@example.com", "203.0.113.7")
        self.assertFalse(identity_service.ensure_password_reset_request_allowed("member@example.com", "203.0.113.7"))

    def test_ip_limit_also_prevents_email_rotation(self) -> None:
        identity_service.record_password_reset_request("first@example.com", "203.0.113.7")
        self.assertFalse(identity_service.ensure_password_reset_request_allowed("second@example.com", "203.0.113.7"))
