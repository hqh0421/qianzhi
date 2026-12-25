"""Native runtime 的确定性步数预算。

模型只提想法，预算是代码判定：分档、软限、停滞检测、收敛提示都在这一层。
不依赖 LangGraph、不读数据库、不打日志——纯函数与不可变值对象，便于穷举测试。

三条设计依据（详见 `docs/research/agent-runtime-open-source-2026-11-11.md`）：

1. **单一全局上限是错的**。同一个常数既容得下浏览器流程（上百步），又给单条
   抽取留了 97 步余量，等于两边都错。预算按任务形状分档。
2. **只有硬墙不够**。硬墙在最后一刻才触发，触发时工作全丢。必须设软限，让模型
   在还有余量时自己收敛，硬墙只作为兜底。
3. **停滞检测比上限更值钱**。上限是钝器，停滞是早于上限出现的信号：同参重调、
   状态不动、两步振荡，都能在还便宜的时候停下。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Literal, Sequence

TaskClass = Literal["single_turn", "extract", "research", "code_edit", "browser"]

# 各任务形状「成功运行的典型步数」。取自业界经验区间，接入 trace 后按 p99 校准。
# 这是起点假设，不是测量值——有真实运行分布后必须替换。
TASK_CLASS_EXPECTED_STEPS: dict[str, int] = {
    "single_turn": 2,  # 一次问答，无工具
    "extract": 6,  # 单记录抽取 / 单文档归纳
    "research": 14,  # 检索、多来源交叉、汇总
    "code_edit": 18,  # 多文件改动 + 测试循环
    "browser": 20,  # 陌生站点的浏览器流程
}

# 软限比例：到 80% 就该开始收敛，而不是等到墙。
SOFT_LIMIT_RATIO = 0.8

# 停滞判定阈值。同参重复 3 次即停，是业界对「人早该改计划了」的校准点。
REPEAT_NUDGE_AT = 2
REPEAT_STOP_AT = 3
# 停滞检测只看最近这些次调用；更早的历史对判断当前是否卡住没有价值。
STAGNATION_WINDOW = 12


@dataclass(frozen=True)
class StepBudget:
    """一次运行的步数预算。total 是硬上限，soft 是收敛线。"""

    task_class: str
    total: int
    soft: int
    expected: int
    undersized: bool

    def at(self, used: int) -> "BudgetProgress":
        return BudgetProgress(used=max(0, used), budget=self)


@dataclass(frozen=True)
class BudgetProgress:
    used: int
    budget: StepBudget

    @property
    def remaining(self) -> int:
        return max(0, self.budget.total - self.used)

    @property
    def exhausted(self) -> bool:
        return self.used >= self.budget.total

    @property
    def should_wrap_up(self) -> bool:
        """是否已过软限：此后不应再开新方向，只允许收尾。"""
        return self.used >= self.budget.soft


@dataclass(frozen=True)
class StagnationVerdict:
    """停滞判定结果。action 决定调用方是继续、提示还是收停。"""

    kind: Literal["none", "repeat", "oscillation"]
    action: Literal["continue", "nudge", "stop"]
    detail: str = ""


def classify_task(tool_names: Sequence[str], *, has_tools: bool = True) -> str:
    """按可用工具集粗分任务形状。

    宁可分错也不阻塞：分档只影响预算与提示文案，不改变任何权限。
    刻意不看用户消息正文——对正文做关键词分类既不稳定也不可解释。
    """
    if not has_tools or not tool_names:
        return "single_turn"
    names = {name.lower() for name in tool_names}
    if names & {"browser", "web_browser", "rpa", "desktop"}:
        return "browser"
    if names & {"research", "web_search", "search", "deep_research"}:
        return "research"
    if names & {"write_file", "edit_file", "apply_patch", "run_tests", "execute_code"}:
        return "code_edit"
    return "extract"


def plan_step_budget(*, task_class: str, max_steps: int) -> StepBudget:
    """把任务形状与 agent 配置合成一个预算。

    `max_steps` 是定义层的硬上限，预算永不越过它。若上限低于该任务形状的典型
    成功步数，标记 undersized——这是配置与用例不匹配的信号，不是运行期问题。
    """
    expected = TASK_CLASS_EXPECTED_STEPS.get(task_class)
    if expected is None:
        expected = TASK_CLASS_EXPECTED_STEPS["extract"]
    total = max(1, int(max_steps))
    soft = max(1, min(total, int(total * SOFT_LIMIT_RATIO) or 1))
    return StepBudget(
        task_class=task_class if task_class in TASK_CLASS_EXPECTED_STEPS else "extract",
        total=total,
        soft=soft,
        expected=expected,
        undersized=total < expected,
    )


def action_fingerprint(name: str, arguments: object) -> str:
    """工具动作指纹：同名同参才算同一动作。

    参数先做规范化（键排序、紧凑分隔、保留非 ASCII），避免同一调用因序列化
    差异被当成两次不同动作，从而漏判重复。
    """
    try:
        canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        canonical = repr(arguments)
    return hashlib.sha256(f"{name}\x00{canonical}".encode("utf-8")).hexdigest()


def detect_stagnation(fingerprints: Sequence[str]) -> StagnationVerdict:
    """判断最近的动作序列是否已经卡住。

    三个检测器，覆盖实际见到的绝大多数空转：
    - 同参重复：同一个调用连做 2 次提示、3 次停；
    - 振荡：A,B,A,B 或 A,B,C,A,B,C 这类短环。

    刻意不做「窗口内动作种类少即判卡死」那一档：周期 2/3 的短环已被上面捕获，
    更长的环要么是合法探索、要么很罕见，加这条只会制造误停。
    """
    recent = [item for item in fingerprints if item][-STAGNATION_WINDOW:]
    if len(recent) < 2:
        return StagnationVerdict("none", "continue")

    streak = 1
    for previous, current in zip(recent[-2::-1], recent[::-1]):
        if previous != current:
            break
        streak += 1
    if streak >= REPEAT_STOP_AT:
        return StagnationVerdict("repeat", "stop", f"同一调用连续 {streak} 次")
    if streak >= REPEAT_NUDGE_AT:
        return StagnationVerdict("repeat", "nudge", f"同一调用连续 {streak} 次")

    for period in (2, 3):
        if len(recent) < period * 2:
            continue
        tail = recent[-period * 2 :]
        if tail[:period] == tail[period:]:
            return StagnationVerdict("oscillation", "nudge", f"动作以 {period} 步为周期振荡")
    return StagnationVerdict("none", "continue")


def wrap_up_nudge(progress: BudgetProgress) -> str:
    """软限提示：告诉模型还剩多少，让它把余量花在交付而不是开新方向。

    这条消息只能追加在消息序列末尾，不能改写 system 开头——前缀缓存按字节
    匹配，动开头会让整个会话的缓存全部失效。
    """
    remaining = progress.remaining
    if progress.budget.undersized:
        return (
            f"本次运行预算仅 {progress.budget.total} 步，低于该类任务通常所需的 "
            f"{progress.budget.expected} 步。请只完成最关键的一步并就现状交付，"
            "不要尝试覆盖完整任务。"
        )
    return (
        f"本次运行已用 {progress.used} 步，剩余 {remaining} 步。"
        "请优先收尾：停止开启新的探索方向，基于已获得的信息给出结论；"
        "若关键信息确实缺失，直接说明缺什么、以及已经确认了什么。"
    )


def budget_exhausted_notice(progress: BudgetProgress) -> str:
    """硬限触发时的交付说明，随结果一起返回给调用方，不伪装成正常完成。"""
    return (
        f"已达本次运行的步数上限（{progress.budget.total} 步，任务类型 "
        f"{progress.budget.task_class}）。以下是基于已获得信息的阶段性结论，"
        "任务未完整完成。"
    )
