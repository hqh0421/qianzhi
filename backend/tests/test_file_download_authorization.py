from pathlib import Path
import unittest


class FileDownloadAuthorizationTests(unittest.TestCase):
    def test_workspace_download_stays_behind_the_authorized_api_proxy(self) -> None:
        source = Path("app/api/v1/file.py").read_text(encoding="utf-8")
        start = source.index('async def workspace_download_file(')
        endpoint = source[start:]

        self.assertIn('require_workspace_capability("file.read")', endpoint)
        self.assertIn("StreamingResponse", endpoint)
        self.assertNotIn("get_presigned_url", endpoint)
        self.assertIn('"Cache-Control": "private, no-store"', endpoint)

