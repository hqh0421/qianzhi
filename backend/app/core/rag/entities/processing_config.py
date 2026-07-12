"""RAG 处理配置实体。"""

from pydantic import BaseModel, Field


class SegmentationConfig(BaseModel):
    """文本切分配置。"""

    separator: str = Field(default="\n", description="分隔符")
    max_tokens: int = Field(default=1500, description="最大 token 数")
    chunk_overlap: int = Field(default=100, description="块重叠数")
    strategy: str = Field(default="recursive", description="分块策略")
    similarity_threshold: float = Field(default=0.75, description="语义分块阈值")
    window_size: int | None = Field(default=None, description="滑动窗口大小")
    window_step: int | None = Field(default=None, description="滑动窗口步长")
    parent_chunk_size: int = Field(default=2000, description="父块大小")
    child_chunk_size: int = Field(default=400, description="子块大小")


class PreProcessingRule(BaseModel):
    """预处理规则。"""

    id: str  # remove_stopwords / remove_extra_spaces / remove_urls_emails
    enabled: bool = True


class ProcessingRule(BaseModel):
    """文档处理规则。"""

    mode: str = Field(default="automatic")  # automatic / custom
    pre_processing_rules: list[PreProcessingRule] = Field(default_factory=list)
    segmentation: SegmentationConfig = Field(default_factory=SegmentationConfig)
