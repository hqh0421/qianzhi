"""约束三分层清单与档位仲裁（19/FR-4）：可收缩框架的声明式约束注册表。

框架约束分三类（规范见 PRODUCT_DIRECTION / 模块 19 FR-4），随模型能力变强命运不同：

* ``scaffold``（能力补丁/脚手架）——防弱模型跑飞的约束，**按档位退役**：强模型档
  下不挂载（省 token/延迟，发挥模型原生规划力）；
* ``fence``（业务契约/围栏）——审批闸门、权限、审计：**任何档位永驻**，不可被
  配置或模型行为绕过（围栏被模型自选 = 围栏不存在）；
* ``foundation``（工程可靠性/地基）——租约/账本/fencing：与模型无关，永驻。

档位（``constraint_profile``）三档，数据驱动（settings/profile 配置，改配置即刻
对新 run 生效，不碰代码——配置热更而非代码热插拔）：

* ``guarded``——弱模型/强管控：全脚手架；
* ``balanced``（默认）——现状口径；
* ``autonomous``——强模型档：计划强制类脚手架退役（plan_and_execute 降级 react，
  收尾否决门随之不适用），**围栏与地基永不退役**。

退役决策的依据来自 RSI 闭环（模型能力分档实测 → 采纳闸门 → 回归门禁）——本模块
只消费档位，不做退役决策（16/FR-13/14 人工拍板口径不变）。
"""

from __future__ import annotations

from typing import Any, Literal

from app.libs.logging import get_logger

logger = get_logger("agent.constraints")

__all__ = [
    "CONSTRAINT_MANIFEST",
    "ConstraintProfile",
    "resolve_execution_strategy",
    "resolve_constraint_profile",
]

ConstraintProfile = Literal["guarded", "balanced", "autonomous"]

#: 约束清单（审计与 RSI 候选空间的数据源；装配点据此决定脚手架挂载）。
#: kind: scaffold=可退役脚手架 / fence=永驻围栏 / foundation=永驻地基。
CONSTRAINT_MANIFEST: tuple[dict[str, Any], ...] = (
    {"name": "required_plan", "kind": "scaffold", "component": "RequiredPlanMiddleware",
     "note": "计划强制：plan_and_execute 的先规划后执行契约"},
    {"name": "finish_gate", "kind": "scaffold", "component": "loop.collect_finish_gates",
     "note": "收尾否决门：提前收尾修正（随 required_plan 退役）"},
    {"name": "budget_boundary", "kind": "fence", "component": "HostModelBoundary",
     "note": "预算硬限/成本护栏：确定性终止，任何档位永驻"},
    {"name": "approval_gate", "kind": "fence", "component": "host_tools.request_approval",
     "note": "审批闸门：集成写挂起/审批键绑定，任何档位永驻"},
    {"name": "permission_deny", "kind": "fence", "component": "tool_safety.requires_confirmation",
     "note": "权限/风险分类：deny 与集成写确认，任何档位永驻"},
    {"name": "compaction", "kind": "foundation", "component": "SummarizationMiddleware",
     "note": "上下文压缩：窗口预算守护（成本/正确性双属性，随窗口自适应）"},
    {"name": "deferred_tools", "kind": "foundation", "component": "DeferredToolMiddleware",
     "note": "延迟工具可见性：checkpoint 派生契约"},
    {"name": "durable_ledger", "kind": "foundation", "component": "postgres_persistence",
     "note": "租约/fencing/账本/outbox：多实例 durable execution"},
)

_VALID_PROFILES = ("guarded", "balanced", "autonomous")


def resolve_constraint_profile(raw: Any, default: str = "balanced") -> str:
    """归一化档位值；非法值回落默认并告警（fail-safe，不因配置错误拒绝启动）。"""
    value = str(raw or "").strip().lower()
    if value in _VALID_PROFILES:
        return value
    if value:
        logger.warning("Unknown constraint_profile %r, falling back to %r", raw, default)
    return default


def resolve_execution_strategy(
    requested: str, *, model_tier: str, constraint_profile: str
) -> str:
    """按档位仲裁执行策略（19/FR-4 核心：脚手架退役 = plan 模式降级 react）。

    * ``autonomous`` 档：plan_and_execute（脚手架最重的模式）降级为 react——
      强模型原生规划力直接发挥，收尾否决门/计划契约随之不适用；
    * 其余档位尊重请求值（execution_mode 语义不变）。
    ``model_tier`` 预留为分档数据入口（RSI 评测产出的模型能力档位），当前档位
    仲裁只看 constraint_profile；分档评测接通后在此扩展。
    """
    del model_tier  # 分档评测接通前的占位；档位数据源见 RSI 闭环（模块 16）
    if constraint_profile == "autonomous" and requested == "plan_and_execute":
        logger.info(
            "Constraint profile autonomous downgrades plan_and_execute to react "
            "(scaffold retirement for strong models)"
        )
        return "react"
    return requested
