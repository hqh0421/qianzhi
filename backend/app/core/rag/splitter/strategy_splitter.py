"""可配置的文本分块策略。

语义 / 延迟分块在没有可用 embedding 服务时使用确定性的词项相似度降级，
保证创建知识库不会因模型暂不可用而失败；真实向量仍由索引管线统一生成。
"""
import re

from app.core.rag.splitter.base import BaseSplitter


class StrategySplitter(BaseSplitter):
    def __init__(self, strategy: str = "recursive", similarity_threshold: float = .75,
                 window_size: int | None = None, window_step: int | None = None, **kwargs):
        super().__init__(**kwargs)
        self.strategy = strategy
        self.similarity_threshold = similarity_threshold
        self.window_size = window_size or self.chunk_size
        self.window_step = window_step or max(1, self.window_size - self.chunk_overlap)

    def split_text(self, text: str) -> list[str]:
        if not text.strip(): return []
        if self.strategy in {"fixed_size", "sliding_window", "late_chunking"}:
            step = self.window_step if self.strategy == "sliding_window" else max(1, self.chunk_size - self.chunk_overlap)
            return [text[i:i + self.window_size if self.strategy == "sliding_window" else i + self.chunk_size]
                    for i in range(0, len(text), step) if text[i:i + self.chunk_size].strip()]
        if self.strategy == "newline":
            return [part for part in re.split(r"\r?\n", text) if part.strip()]
        if self.strategy == "paragraph":
            return self._pack([p for p in re.split(r"\n\s*\n", text) if p.strip()])
        sentences = [s for s in re.split(r"(?<=[。！？.!?])\s*", text) if s.strip()]
        if self.strategy == "sentence": return self._pack(sentences)
        if self.strategy == "semantic": return self._semantic(sentences)
        # recursive: retain established separator priority.
        from app.core.rag.splitter.recursive_splitter import RecursiveCharacterSplitter
        return RecursiveCharacterSplitter(self.chunk_size, self.chunk_overlap, self.separators).split_text(text)

    def _pack(self, units: list[str]) -> list[str]:
        result, current = [], ""
        for unit in units:
            if current and len(current) + len(unit) > self.chunk_size:
                result.append(current); current = current[-self.chunk_overlap:] + unit if self.chunk_overlap else unit
            else: current += unit
        if current: result.append(current)
        return result

    def _semantic(self, sentences: list[str]) -> list[str]:
        if not sentences: return []
        groups, current, previous_words = [], sentences[0], set(sentences[0].lower().split())
        for sentence in sentences[1:]:
            words = set(sentence.lower().split())
            similarity = len(previous_words & words) / max(1, len(previous_words | words))
            if len(current) + len(sentence) > self.chunk_size or similarity < (1 - self.similarity_threshold):
                groups.append(current); current = sentence
            else: current += sentence
            previous_words = words
        groups.append(current)
        return groups
