"""挂起与恢复原语（Phase 4 自研，迁移里风险最高的一块）。

``request_approval`` 今天直接落到 LangGraph 的 ``interrupt``：工具函数在中途
抛异常把整段回滚到节点开头，checkpoint 存下挂起点，审批后代码从**函数第一行**
重跑一遍，跑到 ``interrupt`` 那行取回决定继续。

这个「重放」模型对我们的工具是可接受的，但必须讲清楚原因，否则自研时容易
把顺序写错：

* 审批发生在**副作用账本落库之前**。``host_tools.adapt_tool`` 里 ``interrupt``
  先于 ``persistence_lease.execute_tool``，所以挂起-重放不会重复产生外部效果，
  也不会在账本里留下一条假的 started 记录。
* 反过来，如果哪天有人把 ``interrupt`` 移到账本之后、或移到业务事务内部，
  重放就会重复执行。Phase 4 的自研实现要把这个顺序写成断言，而不是靠注释。

``execution_identity`` 取的是「当前这段工具代码在图里的坐标」，用作幂等账本的
``execution_key`` 一部分——同一个工具调用重放时要拿到同一个 key，这正是上游
``task_id`` / ``checkpoint_ns`` 的作用。Phase 4 用自己的「步骤序号 + 调用 ID」
生成等价坐标。
"""

from __future__ import annotations

from langgraph.runtime import get_runtime
from langgraph.types import interrupt

__all__ = ["execution_identity", "request_approval"]


def request_approval(payload: dict) -> dict:
    """挂起当前运行等待人工决定；恢复时返回宿主给出的决定。

    ``payload`` 必须自带 ``approval_key``：它把审批绑定到「这一次」具体调用上，
    重放后若工具入参或定义发生变化，key 不再匹配，审批作废。
    """
    return interrupt(payload)


def execution_identity() -> tuple[str, str] | None:
    """返回当前工具调用的图内坐标 ``(checkpoint_ns, task_id)``，无图上下文时为 None。

    上游 ``get_runtime()`` 在没有 runnable 上下文时抛 ``RuntimeError``。这里统一
    收敛成 ``None``，让调用方给出「Durable tools require native graph execution
    identity」这种能定位问题的报错，而不是一句与业务无关的框架异常。
    """
    try:
        info = get_runtime().execution_info
    except RuntimeError:
        return None
    if info is None:
        return None
    return info.checkpoint_ns, info.task_id
