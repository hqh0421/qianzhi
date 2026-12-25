"""RSI（Harness 自我改进）相关纯逻辑组件。

只放不依赖数据库、模型与网络的判定逻辑，便于单测覆盖。
产品依据：docs/prd/modules/16-agent-harness-self-improvement.md
"""

from app.core.agent.rsi.candidate_boundary import (
    ALLOWED_EXECUTION_STRATEGIES,
    ALLOWED_SPEC_FIELDS,
    BoundaryResult,
    BoundaryViolation,
    validate_candidate_spec,
)

__all__ = [
    "ALLOWED_EXECUTION_STRATEGIES",
    "ALLOWED_SPEC_FIELDS",
    "BoundaryResult",
    "BoundaryViolation",
    "validate_candidate_spec",
]
