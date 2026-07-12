"""递归字符切分器（对标 Dify RecursiveCharacterTextSplitter）。"""

import re

from app.core.rag.splitter.base import BaseSplitter


class RecursiveCharacterSplitter(BaseSplitter):
    """递归字符切分器。

    按优先级顺序尝试每个分隔符进行递归切分，
    直到每块的大小不超过 chunk_size。
    """

    def split_text(self, text: str) -> list[str]:
        chunks = self._split_text_recursive(text, self.separators)
        return [c for c in chunks if c.strip()]

    def _split_text_recursive(self, text: str, separators: list[str]) -> list[str]:
        """递归切分文本。"""
        final_chunks = []

        separator = separators[0]
        new_separators = separators[1:]

        if separator:
            # 使用正则分割，保留分隔符
            splits = self._split_with_separator(text, separator)
        else:
            splits = list(text)

        # 合并小块到合适大小
        merged = self._merge_splits(splits, separator)

        # 如果还有更多分隔符，且存在过大的块，继续递归
        if new_separators:
            for chunk in merged:
                if self._text_length(chunk) > self.chunk_size:
                    final_chunks.extend(
                        self._split_text_recursive(chunk, new_separators)
                    )
                else:
                    final_chunks.append(chunk)
        else:
            final_chunks = merged

        return final_chunks

    def _split_with_separator(self, text: str, separator: str) -> list[str]:
        """按分隔符分割文本，保留分隔符。"""
        if separator:
            pattern = f"({re.escape(separator)})"
            parts = re.split(pattern, text)
            # 合并文本和分隔符
            result = []
            for i in range(0, len(parts) - 1, 2):
                combined = parts[i] + (parts[i + 1] if i + 1 < len(parts) else "")
                if combined:
                    result.append(combined)
            if parts[-1] and len(parts) % 2 == 1:
                result.append(parts[-1])
            return result
        return list(text)

    def _merge_splits(self, splits: list[str], separator: str) -> list[str]:
        """将小片段合并到合适的块大小。"""
        merged = []
        current_chunk = ""

        for split in splits:
            split_len = self._text_length(split)

            if self._text_length(current_chunk) + split_len <= self.chunk_size:
                current_chunk += split
            else:
                if current_chunk:
                    merged.append(current_chunk)
                # 单个片段过大时继续按字符硬切，不能把超长段落原样作为一个 chunk。
                if split_len > self.chunk_size:
                    for offset in range(0, len(split), self.chunk_size):
                        piece = split[offset: offset + self.chunk_size]
                        if piece:
                            merged.append(piece)
                    current_chunk = ""
                else:
                    current_chunk = split

        if current_chunk:
            merged.append(current_chunk)

        # 应用重叠
        if self.chunk_overlap > 0 and len(merged) > 1:
            result = []
            for i, chunk in enumerate(merged):
                if i > 0:
                    prev_chunk = merged[i - 1]
                    overlap = self._get_overlap(prev_chunk, chunk)
                    if overlap:
                        # 将重叠部分添加到当前块前面
                        chunk = overlap + chunk
                result.append(chunk)
            return result

        return merged

    def _get_overlap(self, prev_chunk: str, curr_chunk: str) -> str:
        """获取前一块的后缀作为重叠。"""
        if self.chunk_overlap <= 0:
            return ""

        # 取前一块的最后 chunk_overlap 个字符
        overlap_text = prev_chunk[-self.chunk_overlap:]
        return overlap_text

    def _text_length(self, text: str) -> int:
        """计算文本长度（字符数，近似 token 数）。"""
        return len(text)
