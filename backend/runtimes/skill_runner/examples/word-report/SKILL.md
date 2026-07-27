---
name: word-report
description: 根据标题和正文生成 Word 文档，用于验证独立 Skill Runner 与 MinIO 产物回传
version: 1.0.0
execution:
  runtime: python
  entrypoint: scripts/main.py
  timeoutSeconds: 30
---

# Word 报告生成器

调用时传入：

- `title`：报告标题。
- `content`：报告正文。

脚本会在输出目录生成 `report.docx`，平台随后将其存入当前工作区的 MinIO 产物路径。

