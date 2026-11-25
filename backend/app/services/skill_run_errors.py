"""Skill Run 稳定失败原因码（模块 10 P0-2）。

目标（P0-2 验收：失败可定位）：所有 Skill 执行失败出口都携带
``errorCode``（稳定枚举）+ ``stage``（validate/run/persist）+ ``recoverable``
+ ``outcome``，与模块 10 W1 的 fetch 原因码同一契约口径。run_user_skill 的
工具结果 data 带上这组键后，前端失败态展示（10/W5）无需改造即可消费。

分类口径（与 fetch_errors 一致）：
- ``permanent``：换 Skill/换参数才有意义 → outcome=source_skipped
- ``retry_later``：Runner/站点侧瞬态（不可达、超时）→ outcome=retry_later
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Skill Run 请求阶段（stage trace 用）
SKILL_STAGE_VALIDATE = "validate"
SKILL_STAGE_RUN = "run"
SKILL_STAGE_PERSIST = "persist"


@dataclass(frozen=True)
class SkillRunReason:
    code: str
    recoverable: bool
    outcome: str
    stage: str
    summary_template: str


#: 稳定原因码表（新增只追加，不改既有 code 字符串——前端/审计已消费）
SKILL_RUN_REASON_CODES: dict[str, SkillRunReason] = {
    "skill_runner_disabled": SkillRunReason(
        "skill_runner_disabled", False, "source_skipped", SKILL_STAGE_VALIDATE, "Skill Runner 未启用"
    ),
    "skill_trust_not_verified": SkillRunReason(
        "skill_trust_not_verified", False, "source_skipped", SKILL_STAGE_VALIDATE, "该 Skill 未经验证，不能执行"
    ),
    "skill_execution_not_declared": SkillRunReason(
        "skill_execution_not_declared", False, "source_skipped", SKILL_STAGE_VALIDATE, "Skill 缺少可执行声明"
    ),
    "skill_package_not_stored": SkillRunReason(
        "skill_package_not_stored", False, "source_skipped", SKILL_STAGE_VALIDATE, "Skill 尚未存储完整执行包"
    ),
    "skill_package_too_large": SkillRunReason(
        "skill_package_too_large", False, "source_skipped", SKILL_STAGE_VALIDATE, "Skill 包超过执行大小限制"
    ),
    "skill_package_hash_mismatch": SkillRunReason(
        "skill_package_hash_mismatch", False, "source_skipped", SKILL_STAGE_VALIDATE, "Skill 包哈希校验失败"
    ),
    "skill_params_too_large": SkillRunReason(
        "skill_params_too_large", False, "source_skipped", SKILL_STAGE_VALIDATE, "Skill 执行参数超过大小限制"
    ),
    "skill_runner_unreachable": SkillRunReason(
        "skill_runner_unreachable", True, "retry_later", SKILL_STAGE_RUN, "无法连接 Skill Runner"
    ),
    "skill_runner_timeout": SkillRunReason(
        "skill_runner_timeout", True, "retry_later", SKILL_STAGE_RUN, "Skill Runner 响应超时"
    ),
    "skill_runner_http_error": SkillRunReason(
        "skill_runner_http_error", True, "retry_later", SKILL_STAGE_RUN, "Skill Runner 请求失败"
    ),
    "skill_runner_invalid_response": SkillRunReason(
        "skill_runner_invalid_response", False, "source_skipped", SKILL_STAGE_RUN, "Skill Runner 返回了无效响应"
    ),
    "skill_runner_run_id_mismatch": SkillRunReason(
        "skill_runner_run_id_mismatch", False, "source_skipped", SKILL_STAGE_RUN, "Skill Runner 返回的 runId 不匹配"
    ),
    "skill_runner_unknown_status": SkillRunReason(
        "skill_runner_unknown_status", False, "source_skipped", SKILL_STAGE_RUN, "Skill Runner 返回了未知状态"
    ),
    "skill_execution_failed": SkillRunReason(
        "skill_execution_failed", False, "source_skipped", SKILL_STAGE_RUN, "Skill 脚本执行失败"
    ),
    "skill_artifact_limit_exceeded": SkillRunReason(
        "skill_artifact_limit_exceeded", False, "source_skipped", SKILL_STAGE_PERSIST, "产物数量超过限制"
    ),
    "skill_artifact_invalid": SkillRunReason(
        "skill_artifact_invalid", False, "source_skipped", SKILL_STAGE_PERSIST, "产物格式错误"
    ),
    "skill_artifact_path_unsafe": SkillRunReason(
        "skill_artifact_path_unsafe", False, "source_skipped", SKILL_STAGE_PERSIST, "产物路径不安全"
    ),
    "skill_artifact_checksum_mismatch": SkillRunReason(
        "skill_artifact_checksum_mismatch", False, "source_skipped", SKILL_STAGE_PERSIST, "产物完整性校验失败"
    ),
    "skill_artifact_too_large": SkillRunReason(
        "skill_artifact_too_large", False, "source_skipped", SKILL_STAGE_PERSIST, "产物超过大小限制"
    ),
    "skill_artifact_persist_failed": SkillRunReason(
        "skill_artifact_persist_failed", True, "retry_later", SKILL_STAGE_PERSIST, "产物持久化失败（已回滚已注册文件）"
    ),
    "skill_artifact_registry_unavailable": SkillRunReason(
        "skill_artifact_registry_unavailable", False, "source_skipped", SKILL_STAGE_PERSIST, "产物持久化需要数据库会话"
    ),
    "skill_run_unexpected_error": SkillRunReason(
        "skill_run_unexpected_error", False, "source_skipped", SKILL_STAGE_RUN, "Skill 执行失败"
    ),
}


class SkillRunError(RuntimeError):
    """携带稳定原因码的 Skill 执行失败信号。

    ``detail`` 是给人看的补充说明（已截断），``summary`` 由码表模板生成，
    可被 Runner/工具层直接转为工具结果 data 的 errorCode/stage/recoverable/outcome。
    """

    def __init__(self, code: str, *, detail: str = "", runner_status: str = "", exit_code: int | None = None) -> None:
        reason = SKILL_RUN_REASON_CODES.get(code)
        if reason is None:
            raise ValueError(f"未登记的 Skill Run 原因码：{code}（只允许 SKILL_RUN_REASON_CODES 内的稳定码）")
        summary = reason.summary_template
        if detail:
            summary = f"{summary}：{detail[:300]}"
        super().__init__(summary)
        self.code = reason.code
        self.stage = reason.stage
        self.recoverable = reason.recoverable
        self.outcome = reason.outcome
        self.summary = summary
        self.runner_status = runner_status
        self.exit_code = exit_code

    def data(self) -> dict[str, Any]:
        """工具结果 data 增量：与 fetch_failure 同构（W1 消费者契约）。"""
        return {
            "errorCode": self.code,
            "stage": self.stage,
            "recoverable": self.recoverable,
            "outcome": self.outcome,
            "errorDetail": self.summary,
            "runnerStatus": self.runner_status or None,
            "exitCode": self.exit_code,
        }


def classify_runner_outcome(status: str, exit_code: int | None) -> SkillRunError | None:
    """Runner 正常响应但执行未成功时的稳定码归类。"""
    normalized = str(status or "").strip().lower()
    if normalized == "succeeded":
        return None
    if normalized == "failed":
        return SkillRunError("skill_execution_failed", runner_status=normalized, exit_code=exit_code)
    return SkillRunError("skill_runner_unknown_status", detail=f"status={normalized}", runner_status=normalized)


def classify_request_error(exc: Exception) -> SkillRunError:
    """httpx 请求层异常 → 稳定码（超时单独分型，Run 行落 timed_out 语义）。"""
    import httpx

    if isinstance(exc, httpx.TimeoutException):
        return SkillRunError("skill_runner_timeout")
    return SkillRunError("skill_runner_unreachable", detail=str(exc)[:200])
