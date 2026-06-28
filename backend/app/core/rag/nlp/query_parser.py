"""查询解析器 - 解析、扩展、改写用户查询。

参考 RAGFlow QueryParser 设计，提供查询扩展能力。
支持：
1. 查询分词与实体提取
2. 同义词扩展
3. 拼写纠错（基础）
4. 查询改写提示词生成
"""

from dataclasses import dataclass, field

from app.core.rag.nlp.tokenizer import RagTokenizer, TokenWeight
from app.libs.logging import get_logger

logger = get_logger("rag.query_parser")


@dataclass
class ParsedQuery:
    """解析后的查询。"""
    original: str = ""
    tokens: list[str] = field(default_factory=list)
    keywords: list[TokenWeight] = field(default_factory=list)
    entities: dict[str, list[str]] = field(default_factory=dict)
    expanded_queries: list[str] = field(default_factory=list)
    is_chinese: bool = False
    is_english: bool = False
    search_terms: list[str] = field(default_factory=list)


@dataclass
class SynonymConfig:
    """同义词配置。"""
    synonyms: dict[str, list[str]] = field(default_factory=dict)


# 常见中文同义词
DEFAULT_CHINESE_SYNONYMS: dict[str, list[str]] = {
    "退款": ["退货", "退钱", "退款申请", "退款流程"],
    "发货": ["配送", "送货", "快递", "物流"],
    "发票": ["收据", "票据", "开票"],
    "价格": ["费用", "金额", "收费", "价钱"],
    "优惠": ["折扣", "促销", "活动", "满减"],
    "客服": ["服务", "咨询", "帮助", "售后"],
    "登录": ["登陆", "signin", "登录账号"],
    "注册": ["signup", "注册账号", "开通"],
    "密码": ["口令", "登录密码"],
    "账号": ["账户", "用户名", "user"],
    "订单": ["交易", "购买", "下单"],
    "支付": ["付款", "结账", "充值"],
    "收货": ["签收", "取货", "到货"],
    "商品": ["产品", "物品", "货物"],
    "质量": ["品质", "质量问题", "好不好"],
    "尺寸": ["大小", "规格", "尺码"],
    "颜色": ["色号", "色彩"],
    "材质": ["面料", "材料", "质地"],
    "保修": ["质保", "维修", "售后"],
    "退换货": ["退换", "退货退款", "换货"],
}

# 常见英文同义词
DEFAULT_ENGLISH_SYNONYMS: dict[str, list[str]] = {
    "refund": ["return", "money back", "chargeback"],
    "shipping": ["delivery", "dispatch", "courier"],
    "invoice": ["receipt", "bill"],
    "price": ["cost", "fee", "amount"],
    "discount": ["promotion", "sale", "deal"],
    "support": ["help", "assistance", "service"],
    "login": ["signin", "sign in", "log in"],
    "register": ["signup", "sign up", "create account"],
    "password": ["passcode", "PIN"],
    "account": ["profile", "user account"],
    "order": ["purchase", "transaction"],
    "payment": ["pay", "checkout"],
}


class QueryParser:
    """查询解析器。

    解析用户查询并扩展搜索词，提升检索召回率。
    """

    def __init__(
        self,
        tokenizer: RagTokenizer | None = None,
        synonym_config: SynonymConfig | None = None,
        enable_expansion: bool = True,
        max_expansion_terms: int = 10,
    ):
        """初始化查询解析器。

        Args:
            tokenizer: 分词器实例
            synonym_config: 同义词配置
            enable_expansion: 是否启用查询扩展
            max_expansion_terms: 最大扩展词数量
        """
        self.tokenizer = tokenizer or RagTokenizer()
        self.synonym_config = synonym_config or SynonymConfig(
            synonyms={**DEFAULT_CHINESE_SYNONYMS, **DEFAULT_ENGLISH_SYNONYMS}
        )
        self.enable_expansion = enable_expansion
        self.max_expansion_terms = max_expansion_terms

    def add_synonyms(self, word: str, synonyms: list[str]) -> None:
        """添加同义词。

        Args:
            word: 原词
            synonyms: 同义词列表
        """
        self.synonym_config.synonyms[word.lower()] = synonyms

    def detect_language(self, text: str) -> tuple[bool, bool]:
        """检测文本语言。

        Args:
            text: 输入文本

        Returns:
            (is_chinese, is_english)
        """
        import re

        has_chinese = bool(re.search(r"[\u4e00-\u9fa5]", text))
        has_english = bool(re.search(r"[a-zA-Z]{3,}", text))
        return has_chinese, has_english

    def parse(self, query: str) -> ParsedQuery:
        """解析查询。

        Args:
            query: 用户输入查询

        Returns:
            解析后的查询结果
        """
        if not query.strip():
            return ParsedQuery()

        # 1. 语言检测
        is_chinese, is_english = self.detect_language(query)

        # 2. 分词
        tokens = self.tokenizer.tokenize(query, remove_stop=True)

        # 3. 关键词提取
        keywords = self.tokenizer.extract_keywords(query, top_k=10)

        # 4. 实体提取
        entities = self.tokenizer.extract_entities(query)

        # 5. 查询扩展
        expanded_queries: list[str] = []
        search_terms = list(tokens)

        if self.enable_expansion:
            # 同义词扩展
            synonym_terms = self._expand_with_synonyms(tokens)
            search_terms.extend(synonym_terms)
            expanded_queries = self._build_expanded_queries(tokens, synonym_terms)

        # 去重
        search_terms = list(dict.fromkeys(search_terms))

        return ParsedQuery(
            original=query,
            tokens=tokens,
            keywords=keywords,
            entities=entities,
            expanded_queries=expanded_queries,
            is_chinese=is_chinese,
            is_english=is_english,
            search_terms=search_terms,
        )

    def _expand_with_synonyms(self, tokens: list[str]) -> list[str]:
        """同义词扩展。

        Args:
            tokens: 分词结果

        Returns:
            扩展的同义词列表
        """
        expanded: list[str] = []
        seen: set[str] = set()

        for token in tokens:
            token_lower = token.lower()
            # 查找同义词
            synonyms = self.synonym_config.synonyms.get(token_lower, [])
            for syn in synonyms:
                if syn not in seen:
                    seen.add(syn)
                    expanded.append(syn)

            # 反向查找（该词是否是其他词的同义词）
            for word, syns in self.synonym_config.synonyms.items():
                if token_lower in syns and word not in seen:
                    seen.add(word)
                    expanded.append(word)

        # 限制扩展数量
        return expanded[:self.max_expansion_terms]

    def _build_expanded_queries(
        self,
        original_tokens: list[str],
        expanded_tokens: list[str],
    ) -> list[str]:
        """构建扩展查询。

        Args:
            original_tokens: 原始分词
            expanded_tokens: 扩展分词

        Returns:
            扩展查询列表
        """
        queries: list[str] = []

        # 原始查询始终保留
        queries.append(" ".join(original_tokens))

        # 组合扩展查询
        if expanded_tokens:
            # 每个扩展词与原查询组合
            for exp_token in expanded_tokens[:5]:
                combined = list(original_tokens)
                combined.append(exp_token)
                queries.append(" ".join(combined))

        return queries[:self.max_expansion_terms]

    def build_search_query(
        self,
        parsed_query: ParsedQuery,
        mode: str = "hybrid",
    ) -> dict:
        """构建搜索查询条件。

        Args:
            parsed_query: 解析后的查询
            mode: 搜索模式（semantic, keyword, hybrid）

        Returns:
            搜索查询字典
        """
        result: dict = {
            "original_query": parsed_query.original,
            "tokens": parsed_query.tokens,
            "search_terms": parsed_query.search_terms,
        }

        if mode == "keyword":
            # 关键词模式：使用所有搜索词
            result["keyword_query"] = " ".join(parsed_query.search_terms)
        elif mode == "semantic":
            # 语义模式：使用原始查询
            result["semantic_query"] = parsed_query.original
        elif mode == "hybrid":
            # 混合模式：原始查询 + 扩展词
            result["semantic_query"] = parsed_query.original
            result["keyword_query"] = " ".join(parsed_query.search_terms)

        return result
