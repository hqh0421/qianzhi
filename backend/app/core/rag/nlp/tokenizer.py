"""分词器 - 中英文分词与词权重计算。

参考 RAGFlow RagTokenizer 设计，提供中英文混合分词能力。
支持：
1. 中英文混合分词
2. 词频统计与权重计算
3. 停用词过滤
4. 特殊 token 保留（邮箱、URL、数字等）
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from app.libs.logging import get_logger

logger = get_logger("rag.tokenizer")


# 默认中文停用词表（常用词）
DEFAULT_CHINESE_STOP_WORDS = {
    "的", "了", "和", "是", "就", "都", "而", "及", "与", "这", "那",
    "但", "然", "却", "因", "所以", "如果", "那么", "什么", "怎么",
    "为什么", "怎么", "哪", "谁", "个", "吗", "吧", "呢", "啊",
    "哦", "嗯", "唉", "呀", "哟", "哈", "嘿", "哇",
    "我们", "你们", "他们", "我", "你", "他", "她", "它",
    "这个", "那个", "这些", "那些", "这里", "那里",
    "现在", "已经", "正在", "将", "会", "可以", "可能", "应该",
    "一个", "两个", "三个", "一些", "很多", "非常", "很", "太",
    "在", "有", "从", "到", "向", "对", "于", "以", "由", "被",
    "上", "下", "里", "外", "中", "间", "前", "后",
    "又", "再", "还", "也", "并", "且", "或", "或者",
}

DEFAULT_ENGLISH_STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "is", "are", "was", "were",
    "be", "been", "being", "have", "has", "had", "do", "does", "did",
    "will", "would", "could", "should", "may", "might", "shall",
    "can", "need", "must", "to", "of", "in", "for", "on", "with",
    "at", "by", "from", "as", "into", "about", "through", "during",
    "before", "after", "above", "below", "between", "under", "again",
    "further", "then", "once", "here", "there", "when", "where", "why",
    "how", "all", "each", "few", "more", "most", "other", "some", "such",
    "no", "nor", "not", "only", "own", "same", "so", "than", "too", "very",
    "just", "because", "if", "while", "although", "though", "even",
    "it", "its", "this", "that", "these", "those",
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves",
    "you", "your", "yours", "yourself", "yourselves",
    "he", "him", "his", "himself", "she", "her", "hers", "herself",
    "they", "them", "their", "theirs", "themselves",
    "what", "which", "who", "whom", "whose",
}

# 特殊模式
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
URL_PATTERN = re.compile(r"https?://[^\s]+|www\.[^\s]+")
NUMBER_PATTERN = re.compile(r"\d+\.?\d*%?")
CHINESE_WORD_PATTERN = re.compile(r"[\u4e00-\u9fa5]+")
ENGLISH_WORD_PATTERN = re.compile(r"[a-zA-Z]+")


@dataclass
class TokenWeight:
    """词及其权重。"""
    token: str
    weight: float = 1.0
    frequency: int = 1


@dataclass
class TokenizeResult:
    """分词结果。"""
    tokens: list[str] = field(default_factory=list)
    token_weights: list[TokenWeight] = field(default_factory=list)
    entities: dict[str, list[str]] = field(default_factory=dict)
    raw_text: str = ""


class RagTokenizer:
    """分词器。

    支持中英文混合分词，可选 jieba 分词或基于正则的基础分词。
    """

    def __init__(
        self,
        use_jieba: bool = True,
        custom_stop_words: set[str] | None = None,
        language: str = "auto",
    ):
        """初始化分词器。

        Args:
            use_jieba: 是否使用 jieba 分词（中文）
            custom_stop_words: 自定义停用词
            language: 语言模式（"auto", "zh", "en"）
        """
        self.use_jieba = use_jieba
        self.language = language
        self._stop_words: set[str] = set()

        # 合并停用词
        if language in ("auto", "zh"):
            self._stop_words.update(DEFAULT_CHINESE_STOP_WORDS)
        if language in ("auto", "en"):
            self._stop_words.update(DEFAULT_ENGLISH_STOP_WORDS)
        if custom_stop_words:
            self._stop_words.update(custom_stop_words)

        # 延迟加载 jieba
        self._jieba_initialized = False
        if use_jieba:
            self._init_jieba()

    def _init_jieba(self) -> None:
        """初始化 jieba 分词器。"""
        try:
            import jieba
            import jieba.analyse

            # 设置词典路径（如有自定义词典）
            # jieba.set_dictionary('path/to/dictionary')

            self._jieba = jieba
            self._jieba_analyse = jieba.analyse
            self._jieba_initialized = True
            logger.debug("jieba tokenizer initialized")
        except ImportError:
            logger.warning("jieba not installed, falling back to regex tokenizer")
            self.use_jieba = False
            self._jieba_initialized = False

    def add_custom_dict(self, dict_path: str) -> None:
        """添加自定义词典。

        Args:
            dict_path: 词典文件路径
        """
        if self._jieba_initialized:
            self._jieba.load_userdict(dict_path)
            logger.info("Loaded custom dictionary: %s", dict_path)

    def add_word(self, word: str, freq: int | None = None) -> None:
        """添加自定义词。

        Args:
            word: 自定义词
            freq: 词频（可选）
        """
        if self._jieba_initialized:
            if freq:
                self._jieba.add_word(word, freq=freq)
            else:
                self._jieba.add_word(word)

    def remove_stop_words(self, tokens: list[str]) -> list[str]:
        """过滤停用词。

        Args:
            tokens: 原始 token 列表

        Returns:
            过滤后的 token 列表
        """
        return [t for t in tokens if t.lower() not in self._stop_words and len(t.strip()) > 0]

    def tokenize(self, text: str, remove_stop: bool = True) -> list[str]:
        """分词。

        Args:
            text: 输入文本
            remove_stop: 是否过滤停用词

        Returns:
            token 列表
        """
        if not text.strip():
            return []

        tokens = []

        # 1. 提取特殊 token（保留完整）
        special_tokens = []
        for pattern in [EMAIL_PATTERN, URL_PATTERN]:
            matches = pattern.findall(text)
            special_tokens.extend(matches)
            # 从原文中移除特殊 token
            for m in matches:
                text = text.replace(m, " ")

        # 2. 中文分词
        if self._jieba_initialized:
            cn_tokens = list(self._jieba.cut(text))
        else:
            # 基础分词：按中文字符和英文字符分割
            cn_tokens = []
            for match in CHINESE_WORD_PATTERN.finditer(text):
                cn_tokens.append(match.group())
            for match in ENGLISH_WORD_PATTERN.finditer(text):
                word = match.group()
                if len(word) > 1:
                    cn_tokens.append(word.lower())

        tokens.extend(cn_tokens)

        # 3. 合并特殊 token
        tokens.extend(special_tokens)

        # 4. 过滤停用词
        if remove_stop:
            tokens = self.remove_stop_words(tokens)

        return [t.strip() for t in tokens if t.strip()]

    def extract_keywords(
        self,
        text: str,
        top_k: int = 20,
        with_weight: bool = True,
    ) -> list[TokenWeight]:
        """提取关键词。

        Args:
            text: 输入文本
            top_k: 返回关键词数量
            with_weight: 是否计算权重

        Returns:
            关键词列表
        """
        if not text.strip():
            return []

        # 使用 jieba TF-IDF 提取
        if self._jieba_initialized and with_weight:
            try:
                keywords = self._jieba_analyse.extract_tags(text, topK=top_k, withWeight=True)
                return [TokenWeight(token=k, weight=w) for k, w in keywords]
            except Exception as e:
                logger.warning("Failed to extract keywords with jieba: %s", e)

        # 回退到基于词频的简单提取
        tokens = self.tokenize(text, remove_stop=True)
        counter = Counter(tokens)
        total = len(tokens) or 1
        return [
            TokenWeight(token=t, weight=round(c / total, 4), frequency=c)
            for t, c in counter.most_common(top_k)
        ]

    def extract_entities(self, text: str) -> dict[str, list[str]]:
        """提取特殊实体。

        Args:
            text: 输入文本

        Returns:
            实体字典 {"emails": [...], "urls": [...], "numbers": [...]}
        """
        entities = {
            "emails": EMAIL_PATTERN.findall(text),
            "urls": URL_PATTERN.findall(text),
            "numbers": NUMBER_PATTERN.findall(text),
        }
        return {k: v for k, v in entities.items() if v}

    def tokenize_with_weights(
        self,
        text: str,
        top_k: int = 50,
    ) -> TokenizeResult:
        """分词并计算权重。

        Args:
            text: 输入文本
            top_k: 关键词数量

        Returns:
            分词结果
        """
        tokens = self.tokenize(text, remove_stop=True)
        keywords = self.extract_keywords(text, top_k=top_k)
        entities = self.extract_entities(text)

        return TokenizeResult(
            tokens=tokens,
            token_weights=keywords,
            entities=entities,
            raw_text=text,
        )

    def compute_term_frequency(self, tokens: list[str]) -> dict[str, float]:
        """计算词频-逆文档频率(TF)权重。

        Args:
            tokens: token 列表

        Returns:
            {token: tf_score} 字典
        """
        if not tokens:
            return {}

        counter = Counter(tokens)
        total = len(tokens)
        return {token: round(count / total, 4) for token, count in counter.items()}
