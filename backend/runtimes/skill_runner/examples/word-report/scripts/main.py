from __future__ import annotations

import json
import os
from pathlib import Path

from docx import Document

input_path = Path(os.environ["QIANZHI_SKILL_INPUT"])
output_dir = Path(os.environ["QIANZHI_SKILL_OUTPUT_DIR"])
payload = json.loads(input_path.read_text(encoding="utf-8"))

document = Document()
document.add_heading(str(payload.get("title") or "千智 Skill 测试报告"), level=1)
document.add_paragraph(str(payload.get("content") or "Skill Runner 已成功生成 Word 文档。"))
document.save(output_dir / "report.docx")

print("Word 文档生成完成")
