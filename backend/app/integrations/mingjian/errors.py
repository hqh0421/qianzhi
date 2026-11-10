"""明鉴调用的错误分类。

区分三类，是因为调用方的处置完全不同：

- `MingjianUnavailableError`：明鉴不可用（网络、超时、5xx）。RSI 降级暂停，主链不受影响。
- `MingjianRejectedError`：明鉴明确拒绝（4xx）。属于我方请求或权限问题，重试无用，须暴露给人。
- `MingjianContractError`：响应结构不符合已核对契约。说明明鉴版本变了，必须停下核对。

把三者揉成一个异常，调用方就只能"全部重试"或"全部忽略"，两种都是错的。
"""

from __future__ import annotations


class MingjianError(Exception):
    """明鉴调用失败的基类。"""


class MingjianDisabledError(MingjianError):
    """未启用明鉴对接（`MINGJIAN_EVAL_ENABLED=false`）。"""


class MingjianUnavailableError(MingjianError):
    """明鉴不可用：连接失败、超时、限流或 5xx。可降级、可稍后重试。"""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class MingjianRejectedError(MingjianError):
    """明鉴拒绝请求（4xx）。重试无用，须暴露请求内容与拒绝原因。"""

    def __init__(self, message: str, *, status_code: int, detail: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class MingjianContractError(MingjianError):
    """明鉴返回值不符合已核对契约（字段缺失、类型不符、枚举未知）。"""


__all__ = [
    "MingjianContractError",
    "MingjianDisabledError",
    "MingjianError",
    "MingjianRejectedError",
    "MingjianUnavailableError",
]
