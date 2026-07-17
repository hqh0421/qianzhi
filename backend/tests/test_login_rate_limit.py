import unittest

from fastapi import HTTPException

from app.services import identity_service


class _Pipeline:
    def __init__(self, store: dict[str, int]) -> None:
        self.store = store
        self.commands: list[tuple[str, str]] = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def incr(self, key: str):
        self.commands.append(("incr", key))

    def expire(self, key: str, _seconds: int, nx: bool = False):
        self.commands.append(("expire", key))

    def execute(self):
        for command, key in self.commands:
            if command == "incr":
                self.store[key] = self.store.get(key, 0) + 1


class _Redis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}
        self.deleted: list[str] = []

    def get(self, key: str):
        return self.store.get(key)

    def pipeline(self):
        return _Pipeline(self.store)

    def delete(self, *keys: str):
        self.deleted.extend(keys)
        for key in keys:
            self.store.pop(key, None)


class LoginRateLimitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_client = identity_service._login_rate_limit_redis
        self.previous_failed = identity_service._login_rate_limit_redis_failed
        self.previous_enabled = identity_service.settings.auth_login_rate_limit_redis_enabled
        identity_service._login_failures.clear()
        identity_service._login_rate_limit_redis_failed = False
        identity_service.settings.auth_login_rate_limit_redis_enabled = True

    def tearDown(self) -> None:
        identity_service._login_rate_limit_redis = self.previous_client
        identity_service._login_rate_limit_redis_failed = self.previous_failed
        identity_service.settings.auth_login_rate_limit_redis_enabled = self.previous_enabled
        identity_service._login_failures.clear()

    def test_redis_counter_blocks_and_success_clears_both_dimensions(self) -> None:
        client = _Redis()
        identity_service._login_rate_limit_redis = client
        for _ in range(identity_service.LOGIN_FAILURE_LIMIT):
            identity_service.record_login_failure("member@example.com", "203.0.113.7")

        with self.assertRaises(HTTPException) as context:
            identity_service.ensure_login_allowed("member@example.com", "203.0.113.7")
        self.assertEqual(context.exception.status_code, 429)
        self.assertEqual(len(client.store), 2)
        self.assertNotIn("member@example.com", " ".join(client.store))

        identity_service.clear_login_failures("member@example.com", "203.0.113.7")
        identity_service.ensure_login_allowed("member@example.com", "203.0.113.7")
        self.assertEqual(client.store, {})

    def test_local_counter_remains_available_when_redis_is_disabled(self) -> None:
        identity_service.settings.auth_login_rate_limit_redis_enabled = False
        identity_service._login_rate_limit_redis = None
        for _ in range(identity_service.LOGIN_FAILURE_LIMIT):
            identity_service.record_login_failure("local@example.com", "")

        with self.assertRaises(HTTPException) as context:
            identity_service.ensure_login_allowed("local@example.com", "")
        self.assertEqual(context.exception.status_code, 429)

