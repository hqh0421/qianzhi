"""宿主工具基类（Phase 1 自研）。

``HostTool`` 是「能被内核调度、且由宿主持有实现与鉴权」的工具对象。上游
``StructuredTool`` 目前承担三件事：Pydantic 入参校验、工具调用 ID 注入、名字与
描述。自研之后这三件事都很轻，不需要继承任何上游基类。
"""

from __future__ import annotations

from langchain_core.tools import InjectedToolCallId, StructuredTool

__all__ = ["CallId", "HostTool"]

#: 内核注入的工具调用 ID。模型不可见、不可伪造，用于幂等账本与审批绑定。
CallId = InjectedToolCallId

#: Phase 1 会替换成自带 ``name`` / ``description`` / ``args_schema`` / ``coroutine``
#: 四个字段的普通类，去掉对上游 Pydantic 模型的继承。
HostTool = StructuredTool
