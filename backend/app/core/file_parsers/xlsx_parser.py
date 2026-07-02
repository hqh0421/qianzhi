"""XLSX 文件解析器。

使用 openpyxl 提取 Excel 表格内容。
对齐 Sim 的 XLSX 解析能力。
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from typing import Any

from app.core.file_parsers.base import FileParseResult
from app.libs.logging import get_logger

logger = get_logger("file_parsers.xlsx")

# 配置：处理大文件的限制
CONFIG = {
    "max_preview_rows": 1000,  # 只保留前 1000 行用于预览
    "max_sample_rows": 100,    # 采样用于元数据
    "max_cell_length": 1000,   # 截断非常长的单元格值
    "max_content_size": 10 * 1024 * 1024,  # 10MB 最大内容大小
}


class XlsxParser:
    """XLSX 文件解析器。"""

    async def parse_buffer(self, buffer: bytes, filename: str = "") -> FileParseResult:
        """解析 XLSX 文件内容。

        Args:
            buffer: XLSX 文件字节内容
            filename: 文件名

        Returns:
            FileParseResult: 包含提取的文本和元数据
        """
        try:
            result = await asyncio.to_thread(self._extract_text, buffer)
            return result
        except Exception as e:
            logger.error("XLSX 解析失败: %s", str(e)[:200])
            return FileParseResult(
                content="",
                metadata={"filename": filename, "error": str(e)[:200]},
                error=str(e),
            )

    def _extract_text(self, buffer: bytes) -> FileParseResult:
        """同步提取 XLSX 文本内容。"""
        from openpyxl import load_workbook

        wb = load_workbook(BytesIO(buffer), read_only=True, data_only=True)

        try:
            content_parts = []
            total_rows = 0
            content_size = 0
            sheet_names = []

            for sheet_name in wb.sheetnames:
                sheet_names.append(sheet_name)
                ws = wb[sheet_name]

                # 获取工作表维度
                if ws.max_row is None or ws.max_column is None:
                    continue

                row_count = ws.max_row
                total_rows += row_count

                # 添加工作表标题
                sheet_header = f"\n=== Sheet: {sheet_name} ===\n"
                content_parts.append(sheet_header)
                content_size += len(sheet_header)

                # 处理行数据
                rows_to_process = min(row_count, CONFIG["max_preview_rows"])
                truncated = False

                for i, row in enumerate(ws.iter_rows(min_row=1, max_row=rows_to_process, values_only=True)):
                    if i == 0:
                        # 第一行作为标题
                        headers = [self._truncate_cell(cell) for cell in row if cell is not None]
                        if headers:
                            header_row = "\t".join(headers)
                            content_parts.append(header_row + "\n")
                            content_parts.append("-" * min(80, len(header_row)) + "\n")
                            content_size += len(header_row) + 82
                    else:
                        # 数据行
                        cells = [self._truncate_cell(cell) for cell in row if cell is not None]
                        if cells:
                            row_text = "\t".join(cells) + "\n"
                            content_parts.append(row_text)
                            content_size += len(row_text)

                            # 检查内容大小限制
                            if content_size > CONFIG["max_content_size"]:
                                truncated = True
                                break

                if row_count > rows_to_process:
                    notice = f"\n[... 共 {row_count:,} 行，显示前 {rows_to_process:,} 行 ...]\n"
                    content_parts.append(notice)
                    truncated = True

                if truncated:
                    break

            full_text = "".join(content_parts).strip()

            metadata = {
                "sheet_count": len(wb.sheetnames),
                "sheet_names": sheet_names,
                "total_rows": total_rows,
                "total_chars": len(full_text),
                "extraction_method": "openpyxl",
            }

            return FileParseResult(
                content=full_text,
                metadata=metadata,
            )
        finally:
            wb.close()

    def _truncate_cell(self, cell: Any) -> str:
        """截断过长的单元格值。"""
        if cell is None:
            return ""

        cell_str = str(cell)

        if len(cell_str) > CONFIG["max_cell_length"]:
            cell_str = cell_str[:CONFIG["max_cell_length"]] + "..."

        return cell_str
