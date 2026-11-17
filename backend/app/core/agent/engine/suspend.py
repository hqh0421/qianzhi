"""挂起与恢复原语（Phase 4 自研）。

自研语义与上游 ``interrupt`` 的「节点级重放」等价，但坐标系统是我们的：

* **挂起**：工具执行器调用 ``request_approval(payload)`` 时，若该 ``call_id``
  还没有人工决定，抛 ``SuspendApproval``。执行循环捕获后把「当前快照 + 全部
  待审批 payload」落库，返回 ``waiting_approval``。
* **恢复**：宿主给出决定后，循环从快照重放。重放前把 ``call_id → decision``
  写入执行上下文（``_resume_decisions`` contextvar）；工具重跑到
  ``request_approval`` 时命中同 ``call_id`` 的决定，**直接返回、不再挂起**。
* **幂等**：重放会重复执行同一轮的全部工具调用——副作用账本
  （``agent_tool_executions``，fingerprint 键控）保证已完成的调用直接返回
  记录结果，不会重复产生外部效果。

两条顺序铁律（Phase 4 自研时写成断言，见 ``framework/host_tools.py``）：

1. 审批发生在**副作用账本落库之前**（``request_approval`` 先于
   ``persistence_lease.execute_tool``）。顺序反了，重放就会重复产生外部效果。
2. 审批发生在**业务事务之外**。放进事务里，挂起会连带回滚已提交的中间结果。

``execution_identity`` 返回当前工具调用的图内坐标 ``(step, call_id)``——重放时
step 与 call_id 都稳定，所以幂等账本的 execution_key 在重放前后一致。
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

__all__ = ["SuspendApproval", "execution_identity", "request_approval", "reset_execution_context"]


class SuspendApproval(Exception):  # noqa: N818 —— 语义是「控制流信号」而非程序错误
    """工具需要人工审批且决定未就位：循环捕获后挂起整个运行。

    ``payload`` 必须自带 ``call_id`` 与 ``approval_key``：前者是重放时匹配
    决定的键，后者把审批绑定到「这一次」具体调用上（重放后工具入参或定义
    变化，key 不再匹配，审批作废）。

    对外暴露 ``id`` / ``value`` 属性（id=call_id，value=payload）——与上游
    ``Interrupt`` 的消费面（``native_response`` / ``resume_public``）对齐，
    循环把挂起对象直接放进返回状态的 ``__interrupt__`` 键。
    """

    def __init__(self, payload: dict[str, Any]) -> None:
        super().__init__(payload.get("call_id") or "")
        self.payload = dict(payload)

    @property
    def id(self) -> str:
        return str(self.payload.get("call_id") or "")

    @property
    def value(self) -> dict[str, Any]:
        return self.payload


class _ExecutionContext:
    """单次运行的工具执行上下文：重放决策表 + 当前坐标。"""

    __slots__ = ("call_id", "decisions", "step")

    def __init__(self, *, decisions: dict[str, dict[str, Any]], call_id: str = "", step: int = 0):
        self.decisions = decisions
        self.call_id = call_id
        self.step = step


_execution_context: ContextVar[_ExecutionContext | None] = ContextVar("agent_execution_context", default=None)


def set_execution_context(*, decisions: dict[str, dict[str, Any]], call_id: str, step: int) -> Any:
    """进入一个工具调用前由循环调用；返回 token 供退出时复位。"""
    return _execution_context.set(
        _ExecutionContext(decisions=decisions, call_id=call_id, step=step)
    )


def reset_execution_context(token) -> None:
    _execution_context.reset(token)


def request_approval(payload: dict[str, Any]) -> dict[str, Any]:
    """请求人工审批；重放时命中同 ``call_id`` 的已存决定则直接返回。

    决定命中时返回 ``{**payload, **decision}``——宿主侧校验 ``approval_key``
    与重算值一致（键序无关的 digest），不匹配即审批作废。
    """
    context = _execution_context.get()
    call_id = payload.get("call_id") or (context.call_id if context else "")
    if context is not None and call_id in context.decisions:
        return {**payload, **context.decisions[call_id]}
    raise SuspendApproval(payload)


def execution_identity() -> tuple[str, str] | None:
    """返回当前工具调用的图内坐标 ``(step, call_id)``，无上下文时为 None。

    幂等账本用坐标拼 ``execution_key``：重放时 step 与 call_id 不变，key 不变，
    账本直接返回已记录的结果。
    """
    context = _execution_context.get()
    if context is None or not context.call_id:
        return None
    return str(context.step), context.call_id
