"""Real sandbox integration gates for the platform environment backend.

Opt-in: set QIANZHI_RUN_INTEGRATION_TESTS=1 with a reachable Qianzhi sandbox
(the compose service or an equivalent container):

    docker run -d --name qianzhi-sandbox -p 127.0.0.1:18194:18194 \\
      -e API_KEY=<CODE_EXECUTION_API_KEY> -e GIN_MODE=release -e WORKER_TIMEOUT=15 \\
      -e ENABLE_NETWORK=true -e SANDBOX_PORT=18194 langgenius/dify-sandbox:0.2.12

These gates run real code through the platform sandbox client and assert the
backend contract on top of it: successful execution, timeout containment,
per-run execution quota and deterministic observations when the service is
unreachable. They never assert network egress behaviour — that belongs to the
sandbox service itself.
"""

import asyncio
import os
import time
import unittest
from unittest.mock import patch

from app.config import settings
from app.core.agent.dynamic_tools.registry_provider import create_static_agent_tool_registry
from app.core.agent.harness.backends.platform import (
    EnvironmentQuota,
    PlatformEnvironmentBackend,
)


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration sandbox service",
)
class PlatformEnvironmentSandboxIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.registry = create_static_agent_tool_registry()

    def _backend(self, **kwargs):
        defaults = {"network_tool_names": (), "file_tool_names": ()}
        defaults.update(kwargs)
        return PlatformEnvironmentBackend(self.registry, **defaults)

    def _run_code(self, backend, payload):
        tool = next(item for item in backend.list_tools() if item.name == "run_code")
        return asyncio.run(tool.executor(payload, None))

    def test_real_python_execution_returns_result_and_stdout(self):
        backend = self._backend()
        result = self._run_code(
            backend,
            {
                "language": "python",
                "code": "def main(input):\n    return {\"sum\": input[\"a\"] + input[\"b\"]}",
                "input_data": {"a": 20, "b": 22},
            },
        )
        self.assertTrue(result.ok, result.summary)
        self.assertEqual(result.data["result"], {"sum": 42})
        self.assertTrue(result.data["resultTruncated"] is False)
        self.assertEqual(backend.budget_snapshot()["codeExecutions"], 1)

    def test_real_javascript_execution_is_supported(self):
        backend = self._backend()
        result = self._run_code(
            backend,
            {
                "language": "javascript",
                "code": "function main(input) {\n  return { doubled: input.value * 2 }\n}",
                "input_data": {"value": 21},
            },
        )
        self.assertTrue(result.ok, result.summary)
        self.assertEqual(result.data["result"], {"doubled": 42})

    def test_backend_timeout_contains_runaway_code(self):
        backend = self._backend(quota=EnvironmentQuota(code_timeout_seconds=2))
        started = time.time()
        result = self._run_code(
            backend,
            {"language": "python", "code": "import time\ntime.sleep(15)"},
        )
        elapsed = time.time() - started
        self.assertFalse(result.ok)
        self.assertLess(elapsed, 10)
        self.assertTrue(
            "失败" in result.summary,
            result.summary,
        )

    def test_execution_quota_stops_real_calls(self):
        backend = self._backend(quota=EnvironmentQuota(max_code_executions=2))
        first = self._run_code(backend, {"language": "python", "code": "print(1)"})
        second = self._run_code(backend, {"language": "python", "code": "print(2)"})
        third = self._run_code(backend, {"language": "python", "code": "print(3)"})
        self.assertTrue(first.ok and second.ok)
        self.assertFalse(third.ok)
        self.assertIn("额度", third.summary)
        self.assertEqual(backend.budget_snapshot()["codeExecutions"], 2)

    def test_unreachable_service_maps_to_deterministic_observation(self):
        backend = self._backend()
        with patch.object(settings, "code_execution_endpoint", "http://127.0.0.1:9"):
            result = self._run_code(backend, {"language": "python", "code": "print(1)"})
        self.assertFalse(result.ok)
        self.assertTrue(result.summary, "unreachable sandbox must produce an observation")

    def test_invalid_input_never_reaches_sandbox(self):
        backend = self._backend()
        result = self._run_code(backend, {"language": "ruby", "code": "puts 1"})
        self.assertFalse(result.ok)
        self.assertIn("参数无效", result.summary)
        self.assertEqual(backend.budget_snapshot()["codeExecutions"], 0)


if __name__ == "__main__":
    unittest.main()
