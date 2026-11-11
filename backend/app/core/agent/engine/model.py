"""模型层基类与流式结果类型（Phase 1 自研）。

Phase 1 的目标是**反转**这层适配：现在是把千智 ``ModelProvider`` 包成一个上游
``BaseChatModel`` 才能塞进图里；自研内核之后，``ModelProvider`` 直接就是内核的
模型接口，``model_adapter`` 只剩「读 ModelConfig → 造 provider」的配置映射。
"""

from __future__ import annotations

from typing import AsyncIterator

from langchain_core.language_models import BaseChatModel
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

__all__ = [
    "ChatGeneration",
    "ChatGenerationChunk",
    "ChatModelBase",
    "ChatResult",
]

#: 内核接受的最小模型接口。Phase 1 会替换为只要求 ``achat()`` 的协议。
ChatModelBase = BaseChatModel

#: Phase 1 的流式接口形状，提前声明便于替换实现时对齐签名。
StreamOf = AsyncIterator[ChatGenerationChunk]
