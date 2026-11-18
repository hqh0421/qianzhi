"""Harness 家服务共享的小工具（omc 纪律：第 3 处相似必须抽共享）。

``new_id``：RSI 编排行主键形态（uuid4 hex 截 24 位）——曾以 ``_new_id`` 私有
函数复制在 experiment/judge/optimization/release 四个服务里，第 4 份拷贝时
抽到这里。
"""

from __future__ import annotations

from uuid import uuid4

__all__ = ["new_id"]


def new_id() -> str:
    return uuid4().hex[:24]
