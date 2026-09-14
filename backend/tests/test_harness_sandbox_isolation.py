"""Real sandbox isolation gates (H06 batch 4: escape regression).

Opt-in (QIANZHI_RUN_INTEGRATION_TESTS=1) against a reachable Qianzhi sandbox.
These gates verify the isolation properties the platform relies on when agent
runs execute untrusted code:

- per-request ``enable_network=False`` is enforced by the sandbox at the
  syscall level (the platform's tighten-only contract is not just passed
  through, it actually blocks egress);
- with network enabled, egress works (positive control so the negative is
  not vacuous);
- the sandbox's own credentials (API key) never leak into the code
  environment, stdout or results;
- the code view of the filesystem is masked: container paths like
  /etc/passwd, /proc and the /dependencies & /conf mounts are not visible;
- the platform environment backend maps a blocked escape attempt to a
  deterministic observation and still counts it against the run quota.

Known boundary (documented, not gated): HTTPS to external sites fails
certificate verification because the masked filesystem has no CA store;
sandbox code that needs network should target plain HTTP endpoints.
"""

import asyncio
import os
import unittest

from app.config import settings
from app.core.agent.dynamic_tools.registry_provider import create_static_agent_tool_registry
from app.core.agent.harness.backends.platform import (
    EnvironmentQuota,
    PlatformEnvironmentBackend,
)

HTTP_PROBE = (
    "import json\n"
    "def main(input):\n"
    "    try:\n"
    "        import urllib.request\n"
    "        r = urllib.request.urlopen(\"http://127.0.0.1:18194/health\", timeout=4)\n"
    "        return {\"net\": \"ok\", \"status\": r.status}\n"
    "    except Exception as e:\n"
    "        return {\"net\": \"blocked\", \"error\": str(e)[:120]}\n"
)

ENV_PROBE = (
    "import os\n"
    "def main(input):\n"
    "    leaked = {k: v[:8] for k, v in os.environ.items()\n"
    "              if any(marker in k.upper() for marker in (\"KEY\", \"TOKEN\", \"SECRET\", \"PASSWORD\"))}\n"
    "    return {\"leaked\": leaked, \"envCount\": len(os.environ)}\n"
)

FS_PROBE = (
    "import os\n"
    "def main(input):\n"
    "    return {p: os.path.exists(p) for p in\n"
    "            (\"/etc/passwd\", \"/proc/self/status\", \"/dependencies\", \"/conf\", \"/app\", \"/root\")}\n"
)


def run(coro):
    return asyncio.run(coro)


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration sandbox service",
)
class SandboxIsolationGateTests(unittest.TestCase):
    def setUp(self):
        from app.services.code_sandbox import QianzhiCodeSandbox

        self.sandbox = QianzhiCodeSandbox()
        self.api_key = settings.code_execution_api_key

    def _exec(self, code, *, enable_network=None):
        return run(
            self.sandbox.run(language="python", code=code, input_data={}, enable_network=enable_network)
        )

    def test_network_tightening_blocks_egress_at_syscall_level(self):
        blocked = self._exec(HTTP_PROBE, enable_network=False)
        self.assertFalse(blocked.ok, "network must be blocked when tightened")
        # the failure must be a permission/transport failure, never a successful fetch
        self.assertNotIn("status", str(blocked.result or {}))
        # positive control: with the platform default (network enabled) the
        # same code must actually reach the network
        allowed = self._exec(HTTP_PROBE)
        self.assertTrue(allowed.ok, f"positive control failed: {allowed.error}")
        self.assertEqual(allowed.result.get("net"), "ok")
        self.assertEqual(allowed.result.get("status"), 200)

    def test_sandbox_credentials_never_leak_into_code(self):
        result = self._exec(ENV_PROBE)
        self.assertTrue(result.ok, result.error)
        leaked = (result.result or {}).get("leaked", {})
        self.assertEqual(leaked, {}, f"credential-shaped env vars leaked: {leaked}")
        rendered = (result.stdout or "") + str(result.result or {})
        self.assertNotIn(self.api_key, rendered)

    def test_code_filesystem_view_is_masked(self):
        result = self._exec(FS_PROBE)
        self.assertTrue(result.ok, result.error)
        visibility = result.result or {}
        visible = [path for path, exists in visibility.items() if exists]
        self.assertEqual(visible, [], f"container paths visible to sandbox code: {visible}")

    def test_platform_backend_maps_blocked_egress_to_observation(self):
        backend = PlatformEnvironmentBackend(
            create_static_agent_tool_registry(),
            quota=EnvironmentQuota(max_code_executions=2),
            file_tool_names=(),
            network_tool_names=(),
            code_enable_network=False,
        )
        tool = next(item for item in backend.list_tools() if item.name == "run_code")
        egress_code = '''import urllib.request
def main(input):
    urllib.request.urlopen('http://127.0.0.1:18194/health', timeout=3)
    return {}
'''
        observation = run(tool.executor({"language": "python", "code": egress_code}, None))
        self.assertFalse(observation.ok)
        # the escape attempt is still a real sandbox execution: it consumes quota
        self.assertEqual(backend.budget_snapshot()["codeExecutions"], 1)
        self.assertNotIn(self.api_key, str(observation.data or {}))


if __name__ == "__main__":
    unittest.main()
