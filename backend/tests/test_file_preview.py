"""通用文件预览端点回归：鉴权 + 工作区归属 + MIME 白名单 + CSP。"""

from __future__ import annotations

import unittest
from pathlib import Path

from app.api.v1.file import is_inline_previewable

ROOT = Path(__file__).parents[1] / "app"


class InlinePreviewWhitelistTests(unittest.TestCase):
    def test_text_image_pdf_are_inline_previewable(self) -> None:
        cases = [
            ("text/markdown", "plan.md"),
            ("text/plain", "notes.txt"),
            ("application/pdf", "paper.pdf"),
            ("image/png", "shot.png"),
            ("application/json", "data.json"),
        ]
        for mime, name in cases:
            with self.subTest(mime=mime):
                self.assertTrue(is_inline_previewable(mime, name))

    def test_office_binaries_are_rejected(self) -> None:
        cases = [
            ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "deck.pptx"),
            ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "doc.docx"),
            ("application/msword", "doc.doc"),
            ("application/vnd.ms-excel", "sheet.xls"),
        ]
        for mime, name in cases:
            with self.subTest(mime=mime):
                self.assertFalse(is_inline_previewable(mime, name))

    def test_svg_is_rejected_even_with_image_mime(self) -> None:
        self.assertFalse(is_inline_previewable("image/svg+xml", "icon.svg"))

    def test_extension_fallback_does_not_open_office_binary(self) -> None:
        # 后缀兜底只允许安全文本/图片，不允许 exe/脚本/二进制
        self.assertTrue(is_inline_previewable("application/octet-stream", "notes.md"))
        self.assertFalse(is_inline_previewable("application/octet-stream", "payload.exe"))
        self.assertFalse(is_inline_previewable("application/octet-stream", "unexpected.bin"))


class PreviewEndpointContractTests(unittest.TestCase):
    def test_preview_endpoint_keeps_authorization_and_sandbox_headers(self) -> None:
        source = (ROOT / "api" / "v1" / "file.py").read_text(encoding="utf-8")
        start = source.index("async def workspace_preview_file(")
        endpoint = source[start:]

        self.assertIn('require_workspace_capability("file.read")', endpoint)
        self.assertIn("DEFAULT_WORKSPACE_ID()", endpoint)  # 工作区归属校验
        self.assertIn('raise HTTPException(status_code=404, detail="文件不存在")', endpoint)
        self.assertIn('raise HTTPException(status_code=415, detail="该类型不支持内嵌预览，请下载后查看")', endpoint)
        self.assertIn('"Content-Disposition": f"inline;', endpoint)
        self.assertIn('"X-Content-Type-Options": "nosniff"', endpoint)
        self.assertIn('headers["Content-Security-Policy"]', endpoint)
        self.assertIn('mime_type.startswith("text/html")', endpoint)  # CSP 只作用于 HTML
        self.assertIn("sandbox; default-src 'none'", endpoint)
        self.assertIn("Cache-Control", endpoint)

    def test_no_edu_courseware_metadata_contract_leaked(self) -> None:
        source = (ROOT / "api" / "v1" / "file.py").read_text(encoding="utf-8")
        self.assertNotIn("presentation_render", source)
        self.assertNotIn("trusted_courseware_html", source)
        self.assertNotIn("lesson_prep", source)
