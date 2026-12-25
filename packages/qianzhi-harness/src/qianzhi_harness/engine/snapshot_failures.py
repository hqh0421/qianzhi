"""快照写入故障语义（18/FR-5 软肋①处置）：瞬态分类 + 有界重试 + 细分错误码。

故障注入对照表登记的软肋①：快照写失败（``store.save_snapshot``）裸抛 →
run ``failed`` 无细分错误码、API 层 500。本模块把失败分两类：

* **瞬态**（连接断/超时/主从切换中）——有界重试（默认 2 次，指数退避），
  重试耗尽抛 :class:`SnapshotWriteUnavailableError`（细分错误码，非裸 500）；
* **数据错误**（schema/约束/fencing 等）——不重试直接抛（重试无意义）。

瞬态判定的边界纪律：引擎层不得 import psycopg（18/FR-1 零上游/内核零依赖
口径），因此用异常类名白名单匹配——psycopg 的 ``OperationalError`` /
``InterfaceError`` 由 persistence 层抛出，到这里已是普通异常对象；标准库
``TimeoutError``/``ConnectionError``/``OSError`` 同类。判定只认类名与
``transient`` 显式标记，不猜错误消息语义。

重试发生在「报文层状态落盘」这一步——模型调用与工具副作用不经过本路径，
重试不会造成副作用重复（账本契约不变）。
"""

from __future__ import annotations

import asyncio

import logging
get_logger = logging.getLogger

logger = get_logger("agent.snapshot_failures")

__all__ = [
    "SnapshotWriteUnavailableError",
    "is_transient_store_failure",
    "save_snapshot_resilient",
]

#: 瞬态失败类名白名单（引擎层零依赖：按类名匹配，不 import 具体 DB 驱动）。
#: psycopg OperationalError/InterfaceError（连接断、超时、切换中）与标准库
#: 连接/超时类都在列；数据错误（约束/语法/schema 校验）不在列。
TRANSIENT_STORE_FAILURE_NAMES = frozenset({
    "OperationalError",
    "InterfaceError",
    "TimeoutError",
    "ConnectionResetError",
    "ConnectionError",
    "OSError",
})


class SnapshotWriteUnavailableError(RuntimeError):
    """快照写入瞬态失败且重试耗尽（细分错误码：``snapshot_unavailable``）。

    与裸 OperationalError 的区别：graph_runtime 据此在 failed 事件 detail
    里标注 ``error_kind=snapshot_unavailable``，运维可区分「DB 暂时不可用
    （重试/接管可续）」与「数据错误（需修数据）」，API 层不再统一 500。
    """

    kind = "snapshot_unavailable"


def is_transient_store_failure(exc: BaseException) -> bool:
    """判定快照写入失败是否瞬态（可重试连接类 vs 数据错误）。"""
    if getattr(exc, "transient", None) is True:
        return True
    name = type(exc).__name__
    if name in TRANSIENT_STORE_FAILURE_NAMES:
        return True
    # 继承链逐级看（psycopg OperationalError 有中间基类，类名白名单覆盖不到
    # 子类自定义异常时沿 __name__ 链兜底一层）。
    for base in type(exc).__mro__[1:3]:
        if base.__name__ in TRANSIENT_STORE_FAILURE_NAMES:
            return True
    return False


async def save_snapshot_resilient(
    store,
    thread_id: str,
    state: dict,
    *,
    next_step: str | None,
    step: int,
    max_retries: int = 2,
    base_delay: float = 0.2,
) -> str:
    """``store.save_snapshot`` 的故障语义包装：瞬态有界重试，耗尽细分码。

    退避 0.2s/0.4s（覆盖主从 promote 的秒级窗口之外的单次抖动；promote
    整体不可用时由上层租约移交/重入恢复，这里不兜长故障）。数据错误不重试。
    """
    attempt = 0
    while True:
        try:
            return await store.save_snapshot(thread_id, state, next_step=next_step, step=step)
        except Exception as exc:
            if not is_transient_store_failure(exc) or attempt >= max_retries:
                if is_transient_store_failure(exc):
                    raise SnapshotWriteUnavailableError(
                        f"snapshot write unavailable after {attempt + 1} attempts: {exc}"
                    ) from exc
                raise
            attempt += 1
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "snapshot write transient failure (attempt %s/%s), retrying in %.1fs: %s",
                attempt, max_retries + 1, delay, type(exc).__name__,
            )
            await asyncio.sleep(delay)
