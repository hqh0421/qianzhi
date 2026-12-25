"""工作流服务：自然语言生成工作流、执行节点。"""

import asyncio
import copy
import hashlib
import json
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tool_safety import approval_key
from app.core.nodes import NodeExecutionContext, NodeExecutionResult, create_default_node_registry
from app.core.nodes.catalog import FROZEN_NODE_TYPES
from app.core.nodes.utils import build_node_inputs, canonicalize_start_variables, start_variable_key
from app.core.workflow import GraphPlanner, WorkflowValidationError
from app.core.workflow.edges import deduplicate_workflow_edges
from app.core.workflow.guardrails import WorkflowGateError, validate_workflow_for_persistence
from app.db.session_factory import session_factory
from app.libs.logging import get_logger, safe_log_preview
from app.models.workflow_run_queue import (
    QUEUE_STATUS_CANCELLED,
    QUEUE_STATUS_EXPIRED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_OUTCOME_UNKNOWN,
    QUEUE_STATUS_PAUSED,
    QUEUE_STATUS_QUEUED,
    WorkflowRunQueue,
)
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.workflow_repository import WorkflowRepository
from app.repositories.workflow_run_queue_repository import (
    OUTCOME_GUARD_KEY,
    OUTCOME_UNKNOWN_OUTPUT,
    QueueRecordMissingError,
    QueueStatusError,
    WorkflowRunQueueRepository,
)
from app.repositories.workflow_run_repository import WorkflowRunRepository
from app.services.workflow_trace_service import build_run_trace_payload
from app.utils.datetime import format_datetime

logger = get_logger("service.workflow")
MAX_WORKFLOW_EDGE_ID_LENGTH = 36
DEFAULT_NODE_TIMEOUT_SECONDS = 120
MIN_NODE_TIMEOUT_SECONDS = 1
MAX_NODE_TIMEOUT_SECONDS = 1800
DEFAULT_NODE_RETRY_DELAY_MS = 300
MAX_NODE_RETRY_COUNT = 3
MAX_NODE_RETRY_DELAY_MS = 5000
IDEMPOTENCY_CACHE_TTL_SECONDS = 300
MAX_CONCURRENT_RUNS_PER_WORKFLOW = 2

# V30-WP-03-5 durable approval：运行行的「等待审批」状态值与审批时限缺省。审批节点
# （human_approval）是冻结目录节点、无超时配置字段——截止时间由引擎
# ``_pause_workflow_for_approval`` 按本缺省计算并落 ``workflow_runs.approval_expires_at``；
# 队列 wake_at 直接取该列，与审批端点的过期判定同源。
WAITING_APPROVAL_STATUS = "waiting_approval"
DEFAULT_APPROVAL_TIMEOUT_MINUTES = 15
WORKFLOW_APPROVAL_EXPIRED_OUTPUT = "工作流审批已超时未处理，运行已过期。"
#: 队列 payload 的批准凭证键（03-5）：worker 续跑时作为 ``approved_approval_id`` 传入引擎
APPROVED_APPROVAL_ID_KEY = "approvedApprovalId"

# V1 single-process execution snapshot. It preserves completed/current steps
# when a task is cancelled before the normal final persistence path. The same
# snapshot is the resume-baseline carrier for the durable queue (V30-WP-03-4):
# ``resumeState`` mirrors the engine state at the last step boundary so the
# worker can hand a paused run to the checkpoint resume path (see
# ``build_resume_checkpoint``).
_ACTIVE_RUN_SNAPSHOTS: dict[str, dict] = {}
_ACTIVE_RUN_TASKS: dict[str, tuple[str, asyncio.Task]] = {}
WorkflowRunEventCallback = Callable[[str, dict], Awaitable[None]]


async def _emit_run_event(
    callback: WorkflowRunEventCallback | None,
    event_type: str,
    payload: dict,
) -> None:
    if callback is None:
        return
    try:
        await callback(event_type, payload)
    except Exception:
        # Progress transport must never change workflow execution semantics.
        logger.exception("Workflow progress callback failed: event=%s", event_type)


def _store_active_run_snapshot(
    run_id: str,
    *,
    steps: list[dict],
    current_step: dict | None = None,
    total_tokens: int = 0,
    resume_state: dict | None = None,
) -> None:
    snapshot_steps = copy.deepcopy(steps)
    if current_step:
        snapshot_steps.append(copy.deepcopy(current_step))
    snapshot: dict = {
        "steps": snapshot_steps,
        "totalTokens": total_tokens,
    }
    if resume_state:
        # ``workflow`` 只存引用：引擎执行期不改写定义，基准构建时再深拷贝
        workflow_ref = resume_state.get("workflow")
        snapshot["resumeState"] = {
            key: copy.deepcopy(value) for key, value in resume_state.items() if key != "workflow"
        }
        snapshot["resumeState"]["workflow"] = workflow_ref
    _ACTIVE_RUN_SNAPSHOTS[run_id] = snapshot


def _pop_active_run_snapshot(run_id: str) -> dict:
    return _ACTIVE_RUN_SNAPSHOTS.pop(run_id, {})


def take_active_run_snapshot(run_id: str) -> dict:
    """取走活动运行快照（worker 侧取消/暂停收口读取已完成步骤的既有机制）。"""
    return _pop_active_run_snapshot(run_id)


#: 运行行的终态（终态不被取消/暂停回写覆盖）
_RUN_TERMINAL_STATUSES = frozenset({"succeeded", "failed", "cancelled", "expired", QUEUE_STATUS_OUTCOME_UNKNOWN})


@dataclass
class QueuedHttpWriteGuard:
    """Worker-local bridge to the durable guard; keyed to the top-level run."""
    run_id: str
    mark_dispatch: Callable[[], Awaitable[None]]
    lock_result: Callable[[], Awaitable[None]]
    crossed: bool = False


_QUEUED_HTTP_GUARD: ContextVar[QueuedHttpWriteGuard | None] = ContextVar("queued_http_guard", default=None)


async def _lock_guarded_result(run_id: str) -> None:
    guard = _QUEUED_HTTP_GUARD.get()
    if guard is not None and guard.crossed and guard.run_id == run_id:
        await guard.lock_result()


def build_resume_checkpoint(
    run_id: str,
    snapshot: dict | None = None,
    *,
    reason: str = "user_paused",
) -> dict:
    """从活动运行快照构建续跑基准（V30-WP-03-4 durable pause）。

    与审批挂起 checkpoint（``_pause_workflow_for_approval``）同构：恢复时作为
    ``run_workflow(resume_checkpoint=...)`` 入参走引擎既有续跑路径——
    ``_run_workflow_with_slot`` 按 ``nextIndex`` 跳过已完成步骤（已完成步骤
    不重跑），从下一个待执行节点继续。

    * ``steps``：已完成步骤（status 非 running/pending）；进行中的一步丢弃，
      恢复后重跑（at-least-once，与故障续跑同口径）；
    * ``nextIndex``：下一个待执行节点在执行计划中的下标（= 已完成步骤数，
      引擎每轮迭代恰追加一步的不变量）；
    * ``workflow``：暂停时的流程定义（恢复不回读最新定义，与审批续跑一致）。

    快照缺失（尚未进入执行循环即被暂停）→ 空基准：恢复即从头执行。返回值
    已做 JSON 规范化，可直接落 JSONB（队列 ``payload["resume"]``）。
    """
    snapshot = snapshot if snapshot is not None else _ACTIVE_RUN_SNAPSHOTS.get(run_id)
    state = dict((snapshot or {}).get("resumeState") or {})
    completed = [
        copy.deepcopy(step)
        for step in (snapshot or {}).get("steps") or []
        if step.get("status") not in ("running", "pending")
    ]
    started_at = state.get("startedAt")
    checkpoint = {
        "runId": run_id,
        "pauseReason": reason,
        "pausedAt": _current_node_time_iso(),
        "steps": completed,
        "stepOutputs": state.get("stepOutputs") or {},
        "variables": state.get("variables") or {},
        "activeEdgeIds": sorted(state.get("activeEdgeIds") or []),
        "errorBranchTaken": list(state.get("errorBranchTaken") or []),
        "totalTokens": int((snapshot or {}).get("totalTokens") or 0),
        "startedAt": started_at or time.time(),
        "elapsedMs": int((time.time() - started_at) * 1000) if started_at else 0,
        "nextIndex": len(completed),
        "workflowId": state.get("workflowId") or "",
        "workflowHash": state.get("workflowHash") or "",
        "targetNodeId": state.get("targetNodeId") or "",
        "workflow": copy.deepcopy(state.get("workflow")),
    }
    return json.loads(json.dumps(checkpoint, ensure_ascii=False, default=str))


def cancel_active_workflow_run(run_id: str, workspace_id: str) -> bool:
    active = _ACTIVE_RUN_TASKS.get(run_id)
    if not active or active[0] != workspace_id or active[1].done():
        return False
    active[1].cancel("user_cancelled")
    return True


# 按节点类型分级的默认超时（参考 Sim 的 plan-based timeout 思路）
# AI 类节点调用外部 LLM API，延迟不可控，需要更宽松的超时
_NODE_TYPE_TIMEOUT_SECONDS: dict[str, int] = {
    "llm": 600,
    "agent": 600,
    "router": 300,
    "translate": 300,
    "evaluator": 300,
    "search": 180,
    "knowledge": 180,
    "code": 120,
    "api": 180,
    "wait": 600,
    "loop": 600,
    "iteration": 600,
}


class WorkflowConcurrencyLimitError(RuntimeError):
    def __init__(self, workflow_id: str, limit: int):
        self.workflow_id = workflow_id
        self.limit = limit
        super().__init__(f"工作流 {workflow_id} 当前运行数已达到上限 {limit}，请稍后再试。")


def _node_timeout_seconds(node: dict) -> float:
    """获取节点超时秒数。

    优先级：节点配置 > 节点类型默认值 > 全局默认值。
    按节点类型动态调整：AI 类节点（LLM/Agent 等）300s，
    网络类节点（API/Search/Knowledge）60s，其余 30s。
    """
    config = node.get("config") or {}
    raw_timeout = (
        config.get("timeoutSeconds") or config.get("timeout") or config.get("timeoutSec") or node.get("timeoutSeconds")
    )
    if raw_timeout not in (None, ""):
        try:
            value = float(raw_timeout)
            return min(MAX_NODE_TIMEOUT_SECONDS, max(MIN_NODE_TIMEOUT_SECONDS, value))
        except (TypeError, ValueError):
            pass

    node_type = (node.get("type") or "").strip()
    return _NODE_TYPE_TIMEOUT_SECONDS.get(node_type, DEFAULT_NODE_TIMEOUT_SECONDS)


def _format_timeout_seconds(timeout_seconds: float) -> str:
    if float(timeout_seconds).is_integer():
        return str(int(timeout_seconds))
    return f"{timeout_seconds:.1f}".rstrip("0").rstrip(".")


def _node_retry_count(node: dict) -> int:
    config = node.get("config") or {}
    raw_retry_count = (
        config.get("retryCount") or config.get("maxRetries") or config.get("retries") or node.get("retryCount")
    )
    if raw_retry_count in (None, ""):
        return 0
    try:
        value = int(raw_retry_count)
    except (TypeError, ValueError):
        return 0
    retries = min(MAX_NODE_RETRY_COUNT, max(0, value))
    if retries and not _node_allows_retry(node):
        logger.warning(
            "Retries suppressed for potentially non-idempotent node: node=%s type=%s",
            node.get("id") or "-",
            node.get("type") or "-",
        )
        return 0
    return retries


def _node_allows_retry(node: dict) -> bool:
    """Keep retries safe by default for operations that may create side effects.

    HTTP reads are retryable. HTTP write methods and generic tool calls require
    an explicit ``retryNonIdempotent`` opt-in because the remote side may have
    completed the request before a timeout or transport error was observed.
    """
    node_type = str(node.get("type") or "").strip()
    if node_type not in {"api", "tool"}:
        return True

    config = node.get("config") or {}
    if bool(config.get("retryNonIdempotent")):
        return True
    if node_type == "tool":
        return False

    method = str(config.get("method") or "GET").upper()
    return method in {"GET", "HEAD", "OPTIONS", "TRACE"}


def _node_retry_delay_ms(node: dict) -> int:
    config = node.get("config") or {}
    raw_delay = config.get("retryDelayMs") or config.get("retryDelay") or node.get("retryDelayMs")
    if raw_delay in (None, ""):
        return DEFAULT_NODE_RETRY_DELAY_MS
    try:
        value = int(raw_delay)
    except (TypeError, ValueError):
        return DEFAULT_NODE_RETRY_DELAY_MS
    return min(MAX_NODE_RETRY_DELAY_MS, max(0, value))


_idempotency_lock = asyncio.Lock()
_idempotency_cache: dict[str, dict] = {}
_workflow_run_limit_lock = asyncio.Lock()
_workflow_active_run_counts: dict[str, int] = {}


def _run_idempotency_cache_key(
    workspace_id: str,
    workflow_id: str,
    input_text: str,
    target_node_id: str | None,
    idempotency_key: str,
) -> str:
    payload = json.dumps(
        {
            "workspaceId": workspace_id,
            "workflowId": workflow_id,
            "input": input_text,
            "targetNodeId": target_node_id or "",
            "idempotencyKey": idempotency_key,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _clone_run_result(result: dict) -> dict:
    return json.loads(json.dumps(result, ensure_ascii=False))


async def _get_or_create_idempotency_entry(cache_key: str) -> tuple[asyncio.Future, bool]:
    now = time.time()
    async with _idempotency_lock:
        expired_keys = [
            key for key, entry in _idempotency_cache.items() if entry["expiresAt"] <= now and entry["future"].done()
        ]
        for key in expired_keys:
            _idempotency_cache.pop(key, None)
        entry = _idempotency_cache.get(cache_key)
        if entry and entry["expiresAt"] > now:
            return entry["future"], False
        future = asyncio.get_running_loop().create_future()
        _idempotency_cache[cache_key] = {
            "future": future,
            "expiresAt": now + IDEMPOTENCY_CACHE_TTL_SECONDS,
        }
        return future, True


async def _drop_idempotency_entry(cache_key: str) -> None:
    async with _idempotency_lock:
        _idempotency_cache.pop(cache_key, None)


async def _acquire_workflow_run_slot(workflow_id: str) -> None:
    async with _workflow_run_limit_lock:
        active_count = _workflow_active_run_counts.get(workflow_id, 0)
        if active_count >= MAX_CONCURRENT_RUNS_PER_WORKFLOW:
            raise WorkflowConcurrencyLimitError(workflow_id, MAX_CONCURRENT_RUNS_PER_WORKFLOW)
        _workflow_active_run_counts[workflow_id] = active_count + 1


async def _release_workflow_run_slot(workflow_id: str) -> None:
    async with _workflow_run_limit_lock:
        active_count = _workflow_active_run_counts.get(workflow_id, 0)
        if active_count <= 1:
            _workflow_active_run_counts.pop(workflow_id, None)
            return
        _workflow_active_run_counts[workflow_id] = active_count - 1


# ── 内存存储（后续迁移到数据库） ──────────────────────────────
_workflows: list[dict] = []

# ── 节点目录（参考 Sim blocks/registry + Dify + n8n） ────────
NODE_CATALOG = """
可用节点类型（type 字段只能从以下选择）：

【流程控制】
- start: 开始节点，定义用户输入变量。无输入，一个输出(output)。
- end: 结束节点，汇总结果返回用户。一个输入(input)，无输出。
- condition: 条件分支。一个输入，两个输出(true/false)。config: {conditions: [{variable, operator, value}], logicalOperator: "AND"|"OR"}。operator: equals/not_equals/contains/greater_than/less_than/is_empty/is_not_empty。
- loop: 循环节点，遍历列表逐项处理。一个输入，两个输出(item/done)。config: {listVariable, iterationLimit}。
- iteration: 迭代执行节点（循环体内部）。
- parallel: 并行执行多分支后汇合。
- error: 错误处理节点，捕获上游错误执行降级逻辑。

【AI/LLM】
- llm: 调用大语言模型。一个输入，一个输出(output)。config: {systemPrompt, model, contextEnabled, contextVariable, visionEnabled, visionVariable, structuredOutputEnabled, responseFormat, temperature, maxTokens}。
- agent: 自主推理的 AI Agent，可调用工具。一个输入，一个输出(output)。config: {model, prompt, tools}。
- classifier: 根据输入内容自动分类路由。一个输入，多个输出(分类结果)。config: {classes: [{name, description}]}。

【数据处理】
- template: 文本模板处理。一个输入，一个输出。config: {template: "模板字符串，节点输出用 {{nodeId.output}} / {{nodeId.字段}}，开始节点输入可用 {{start.query}}"}。
- code: 执行 JavaScript/Python 代码。一个输入，一个输出(output)。config: {code, language, timeoutSeconds}。运行失败时错误写入节点运行结果，不作为画布出口。
- variable: 变量赋值/更新。一个输入，一个输出。config: {variableName, value}。
- var-agg: 变量聚合，收集多个分支输出合并。多个输入，一个输出。
- param-extract: 从文本提取结构化参数。一个输入，一个输出。config: {parameters: [{name, type, description}]}。
- datetime: 获取/格式化当前时间。一个输入，一个输出。config: {format}。
- json: JSON 解析/转换。一个输入，一个输出。
- list: 列表拆分/聚合/过滤。一个输入，多个输出。
- calculator: 数学表达式计算。一个输入，一个输出。config: {expression}。

【集成/工具】
- api: HTTP 请求。一个输入，两个输出(response/status)。config: {method, url, headers, body}。
- search: 确定性联网查询。config: {query, fetchMode: "search_only"|"static"|"enhanced", maxResults, fetchMaxResults, fetchMaxChars, dynamicMaxResults, timeRange}。默认 static；enhanced 仅对动态不完整页面升级，且不使用 AI 浏览器兜底。
- webhook: HTTP 触发入口（类似 start 但接受 HTTP 请求）。无输入，一个输出。
- tool: 调用注册的工具（搜索/数据库等）。一个输入，一个输出。

【通信/通知】
- slack: 发送 Slack 消息。一个输入。
- gmail: 发送邮件。一个输入。
- wecom: 发送企业微信消息。一个输入。
- discord: 发发 Discord 消息。一个输入。
"""


def _get_node_branch_handles(node: dict) -> list[str] | None:
    """从节点配置中提取合法的分支 handle ID 列表。"""
    node_type = str(node.get("type", ""))
    if node_type in ("loop", "iteration"):
        return ["item", "done"]
    if node_type != "condition":
        return None

    config = node.get("config") or {}
    if_else_config = config.get("ifElseConfig")
    if isinstance(if_else_config, str) and if_else_config.strip():
        try:
            import json

            if_else_config = json.loads(if_else_config)
        except Exception:
            if_else_config = None
    if not isinstance(if_else_config, dict):
        return ["true", "false"]

    handles: list[str] = []
    # 优先从 _targetBranches 读取
    target_branches = if_else_config.get("_targetBranches")
    if isinstance(target_branches, list):
        for branch in target_branches:
            if isinstance(branch, dict):
                branch_id = str(branch.get("id") or "").strip()
                if branch_id:
                    handles.append(branch_id)
    # 补充 cases 中有但 _targetBranches 中没有的 case_id
    cases = if_else_config.get("cases")
    if isinstance(cases, list):
        handle_set = set(handles)
        for case in cases:
            if isinstance(case, dict):
                case_id = str(case.get("case_id") or "").strip()
                if case_id and case_id not in handle_set:
                    handles.append(case_id)
                    handle_set.add(case_id)

    return handles if handles else ["true", "false"]


def _repair_missing_branch_handles(workflow: dict) -> dict:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return workflow

    # 构建每个节点的合法 branch handles 映射
    node_handles: dict[str, list[str]] = {}
    for node in nodes:
        if isinstance(node, dict):
            nid = node.get("id")
            handles = _get_node_branch_handles(node)
            if handles and nid:
                node_handles[nid] = handles

    outgoing_index: dict[str, int] = {}
    repaired_edges: list[dict] = []
    changed = False
    for edge in edges:
        if not isinstance(edge, dict):
            repaired_edges.append(edge)
            continue
        repaired = dict(edge)
        source = repaired.get("source")
        defaults = node_handles.get(source)
        current_handle = repaired.get("sourceHandle")
        if defaults and not current_handle:
            index = outgoing_index.get(source, 0)
            repaired["sourceHandle"] = defaults[min(index, len(defaults) - 1)]
            outgoing_index[source] = index + 1
            changed = True
        elif defaults and current_handle not in defaults:
            index = outgoing_index.get(source, 0)
            repaired["sourceHandle"] = defaults[min(index, len(defaults) - 1)]
            outgoing_index[source] = index + 1
            changed = True
        elif defaults:
            outgoing_index[source] = outgoing_index.get(source, 0) + 1
        repaired_edges.append(repaired)

    if changed:
        workflow = {**workflow, "edges": repaired_edges}
    return workflow


def build_initial_variables(input_text: str) -> dict[str, object]:
    normalized_input = input_text or ""
    variables: dict[str, object] = {
        "input": normalized_input,
        "query": normalized_input,
    }

    for part in re.split(r"[;\n；]+", normalized_input):
        item = part.strip()
        if not item:
            continue
        if "=" in item:
            key, value = item.split("=", 1)
        elif ":" in item:
            key, value = item.split(":", 1)
        elif "：" in item:
            key, value = item.split("：", 1)
        else:
            continue
        key = key.strip()
        value = value.strip()
        if key:
            variables[key] = value
    return variables


def make_workflow_error_message(error: Exception) -> str:
    """Return a user-facing workflow execution error message."""
    message = str(error)
    if isinstance(error, WorkflowValidationError):
        if "sourceHandle" in message:
            return (
                "工作流连线配置不完整：条件分支或循环节点的出口没有指定分支。"
                "请打开相关节点，确认每条下游连线分别连接到“是/否”或“继续/完成”等出口后再运行。"
            )
        if "至少一个" in message or "入口" in message or "结束" in message:
            return f"工作流结构不完整：{message}"
        return f"工作流结构校验失败：{message}"
    if isinstance(error, ValueError):
        return message
    return "工作流运行失败：服务暂时无法完成本次执行，请稍后重试；如果仍失败，请检查节点配置和模型配置。"


# ── 公开 API ──────────────────────────────────────────────────


def workflow_to_dict(workflow, nodes=None, edges=None) -> dict:
    """ORM workflow 转前端需要的 camelCase JSON。"""
    if nodes is None:
        node_items = workflow.nodes_snapshot or []
    else:
        node_items = [
            {
                "id": node.id,
                "type": node.node_type,
                "title": node.title,
                "description": node.description,
                "config": node.config or {},
                "position": {"x": node.position_x, "y": node.position_y},
                "enabled": node.enabled,
                "outputs": node.outputs or {},
                "data": node.data or {},
            }
            for node in nodes
        ]
    if edges is None:
        edge_items = workflow.edges_snapshot or []
    else:
        edge_items = [
            {
                "id": edge.id,
                "source": edge.source_node_id,
                "target": edge.target_node_id,
                "sourceHandle": edge.source_handle,
                "targetHandle": edge.target_handle,
            }
            for edge in edges
        ]

    return {
        "id": workflow.id,
        "name": workflow.name,
        "description": workflow.description,
        "prompt": workflow.prompt,
        "nodes": node_items,
        "edges": edge_items,
        "settings": workflow.settings or {"manualReviewRequired": True},
        "pinned": workflow.pinned_at is not None,
        "pinnedAt": format_datetime(workflow.pinned_at) if workflow.pinned_at else None,
        "createdAt": format_datetime(workflow.created_at),
        "updatedAt": format_datetime(workflow.updated_at),
    }


def workflow_definition_hash(workflow: dict) -> str:
    """Stable hash of executable workflow content, excluding editor metadata."""
    definition = {
        "id": workflow.get("id"),
        "name": workflow.get("name"),
        "description": workflow.get("description", ""),
        "prompt": workflow.get("prompt", ""),
        "nodes": workflow.get("nodes") or [],
        "edges": workflow.get("edges") or [],
        "settings": workflow.get("settings") or {},
    }
    raw = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def list_workflows() -> list[dict]:
    # Deprecated dev fallback:
    # 这是 DB 不可用时给 API 层兜底的内存工作流列表。
    # 当前主链路已经以 PostgreSQL 为准，待 Alembic baseline 和本地初始化彻底稳定后可移除。
    return _workflows


def get_workflow(workflow_id: str) -> dict | None:
    # Deprecated dev fallback:
    # 保留给少量 DB fallback 调用，后续和 list_workflows/save_workflow 一起清理。
    for wf in _workflows:
        if wf["id"] == workflow_id:
            return wf
    return None


def save_workflow(workflow: dict) -> dict:
    # Deprecated dev fallback:
    # 仅用于 DB 写失败时的临时内存保存，不应继续扩散到新链路。
    global _workflows
    canonicalize_start_variables(workflow)
    removed_duplicate_edges = deduplicate_workflow_edges(workflow)
    if removed_duplicate_edges:
        logger.info(
            "Normalized duplicate workflow edges before memory save: workflow=%s removedEdgeIds=%s",
            workflow.get("id", ""),
            [edge.get("id") for edge in removed_duplicate_edges],
        )
    _workflows = [wf for wf in _workflows if wf["id"] != workflow["id"]]
    _workflows.insert(0, workflow)
    _workflows = _workflows[:50]
    return workflow


async def list_workflows_db(session: AsyncSession, tenant_id: str | None = None) -> list[dict]:
    repo = WorkflowRepository(session)
    rows = await repo.list(tenant_id=tenant_id)
    workflows = []
    for row in rows:
        nodes = sorted(row.nodes, key=lambda node: (node.created_at is None, node.created_at))
        edges = row.edges
        workflows.append(workflow_to_dict(row, nodes, edges))
    return workflows


async def get_workflow_db(session: AsyncSession, workflow_id: str, tenant_id: str | None = None) -> dict | None:
    repo = WorkflowRepository(session)
    row = await repo.get(workflow_id, tenant_id=tenant_id)
    if not row:
        return None
    nodes = await repo.get_nodes(row.id)
    edges = await repo.get_edges(row.id)
    return workflow_to_dict(row, nodes, edges)


async def update_workflow_list_entry_db(
    session: AsyncSession,
    workflow_id: str,
    tenant_id: str | None = None,
    *,
    name: str | None = None,
    pinned: bool | None = None,
) -> dict | None:
    repo = WorkflowRepository(session)
    row = await repo.get(workflow_id, tenant_id=tenant_id)
    if not row:
        return None
    await repo.update_list_entry(row, name=name, pinned=pinned)
    nodes = await repo.get_nodes(row.id)
    edges = await repo.get_edges(row.id)
    return workflow_to_dict(row, nodes, edges)


async def update_workflow_pinned_db(
    session: AsyncSession,
    workflow_id: str,
    pinned: bool,
    tenant_id: str | None = None,
) -> dict | None:
    return await update_workflow_list_entry_db(
        session,
        workflow_id,
        tenant_id=tenant_id,
        pinned=pinned,
    )


async def _reject_new_frozen_nodes(
    repo: WorkflowRepository, workflow_id: str, workflow: dict, tenant_id: str | None
) -> None:
    """FRZ-2 存量只读兼容闸门（V30-WP-FRZ-2）：禁止新增冻结节点实例。

    口径（NODE_CONTRACT_FREEZE_V3 冻结清单定稿 §C6 缺省）：存量冻结节点实例
    可打开、可按原样运行、参数可编辑；**新增实例一律拒绝**（legacy_node_frozen）。
    save_workflow_db 是全部图写路径（保存/copilot 确认/生成/agent 编辑/预览）的
    唯一闸口，在本层拦截即可全覆盖。
    """
    incoming_nodes = workflow.get("nodes") or []
    if not incoming_nodes:
        return
    existing_row = await repo.get(workflow_id, tenant_id=tenant_id)
    existing_ids: set[str] = set()
    if existing_row is not None:
        existing_ids = {node.id for node in await repo.get_nodes(workflow_id)}
    new_frozen = [
        f"{node.get('id')}({node.get('type')})"
        for node in incoming_nodes
        if isinstance(node, dict)
        and node.get("type") in FROZEN_NODE_TYPES
        and str(node.get("id")) not in existing_ids
    ]
    if new_frozen:
        raise WorkflowGateError(
            "legacy_node_frozen: 新增冻结节点 " + ", ".join(new_frozen[:10])
            + "——细粒度节点库已冻结（存量只读兼容：参数可编辑、不可新增），"
            "请改用计划/能力块编排（见 docs/tech/agent/NODE_CONTRACT_FREEZE_V3.md）"
        )


async def save_workflow_db(
    session: AsyncSession,
    workflow: dict,
    tenant_id: str | None = None,
    *,
    reject_lint: bool = True,
) -> dict:
    canonicalize_start_variables(workflow)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    workflow.setdefault("createdAt", now)
    workflow["updatedAt"] = now
    removed_duplicate_edges = deduplicate_workflow_edges(workflow)
    if removed_duplicate_edges:
        logger.info(
            "Normalized duplicate workflow edges before DB save: workflow=%s removed=%s",
            workflow.get("id", ""),
            safe_log_preview(removed_duplicate_edges, limit=1200),
        )
    enrich_workflow_metadata(workflow)
    validate_workflow_for_persistence(workflow, reject_lint=reject_lint)
    repo = WorkflowRepository(session)
    await _reject_new_frozen_nodes(repo, str(workflow.get("id") or ""), workflow, tenant_id)
    row = await repo.upsert_definition(workflow, tenant_id=tenant_id)
    if tenant_id:
        from app.services.workflow_schedule_service import WorkflowScheduleService

        await WorkflowScheduleService(session).sync_declarative_nodes(
            workspace_id=tenant_id,
            workflow=workflow,
        )
    workflow["pinned"] = row.pinned_at is not None
    workflow["pinnedAt"] = format_datetime(row.pinned_at) if row.pinned_at else None
    return workflow


async def delete_workflow_db(session: AsyncSession, workflow_id: str, tenant_id: str | None = None) -> bool:
    """删除工作流（DB + 内存）。"""
    conversation_repo = ConversationRepository(session)
    if not tenant_id:
        raise ValueError("缺少工作区上下文")
    await conversation_repo.delete_by_workflow(workflow_id, tenant_id)

    repo = WorkflowRepository(session)
    deleted = await repo.delete(workflow_id, tenant_id=tenant_id)
    global _workflows
    _workflows = [wf for wf in _workflows if wf["id"] != workflow_id]
    return deleted


async def list_workflow_runs_db(
    session: AsyncSession, workflow_id: str, limit: int = 20, tenant_id: str | None = None
) -> list[dict]:
    repo = WorkflowRunRepository(session)
    rows = await repo.list_by_workflow(workflow_id, limit=limit, tenant_id=tenant_id)
    return [_serialize_workflow_run(row) for row in rows]


async def list_all_workflow_runs_db(
    session: AsyncSession,
    *,
    limit: int = 50,
    tenant_id: str | None = None,
    workflow_id: str | None = None,
    status: str | None = None,
    search: str | None = None,
    sort: str = "created_at",
    order: str = "desc",
) -> list[dict]:
    repo = WorkflowRunRepository(session)
    rows = await repo.list_all(
        limit=limit,
        tenant_id=tenant_id,
        workflow_id=workflow_id,
        status=status,
        search=search,
        sort=sort,
        order=order,
    )
    return [_serialize_workflow_run(row) for row in rows]


def collect_workflow_run_artifacts(steps: list[dict]) -> dict:
    files: dict[str, dict] = {}
    structured_outputs: dict[str, object] = {}

    def visit(value: object) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item)
            return
        if not isinstance(value, dict):
            return
        file_id = value.get("id") or value.get("fileId")
        if isinstance(file_id, str) and file_id.startswith("file_"):
            files.setdefault(
                file_id,
                {
                    "id": file_id,
                    "name": value.get("name") or file_id,
                    "mimeType": value.get("mime_type") or value.get("mimeType") or "application/octet-stream",
                    "size": value.get("size") if isinstance(value.get("size"), int) else None,
                },
            )
        for item in value.values():
            visit(item)

    for step in steps:
        outputs = step.get("outputs") or {}
        visit(outputs)
        if step.get("type") == "end" and outputs:
            structured_outputs[str(step.get("title") or step.get("nodeId") or "结束节点")] = outputs
    return {"files": list(files.values()), "structuredOutputs": structured_outputs}


def _serialize_workflow_run(row) -> dict:
    steps = row.steps or []
    return {
        **{
            "id": row.id,
            "workflowId": row.workflow_id,
            "workflowName": row.workflow_name,
            "invocationSource": row.invocation_source or "platform",
            "input": row.input,
            "output": row.output,
            "status": row.status,
            "steps": steps,
            "currentStep": _infer_current_step(steps),
            "progress": _calculate_run_progress(steps),
            "model": row.model,
            "tokens": row.tokens,
            "durationMs": row.duration_ms,
            "createdAt": format_datetime(row.created_at),
            "approvalId": row.approval_id,
            "approvalStatus": row.approval_status,
            "approvalRequest": (row.checkpoint or {}).get("approvalRequest"),
            "artifacts": collect_workflow_run_artifacts(steps),
        },
        **(
            {"traceSpans": row.trace_spans or [], "traceSummary": row.trace_summary or {}}
            if (row.trace_spans or row.trace_summary)
            else build_run_trace_payload(
                steps, row.input, row.output, row.status, row.duration_ms, row.model, row.tokens
            )
        ),
    }


async def get_workflow_run_steps_db(session: AsyncSession, run_id: str, tenant_id: str | None = None) -> dict | None:
    repo = WorkflowRunRepository(session)
    run = await repo.get(run_id, tenant_id=tenant_id)
    if not run:
        return None
    steps = await repo.list_steps(run_id)
    trace_steps = [
        {
            "id": step.id,
            "runId": step.run_id,
            "workflowId": step.workflow_id,
            "nodeId": step.node_id,
            "title": step.node_title,
            "type": step.node_type,
            "status": step.status,
            "input": step.input,
            "output": step.output,
            "error": step.error,
            "durationMs": step.duration_ms,
            "data": step.data or {},
            "inputs": (step.data or {}).get("inputs", {}),
            "outputs": (step.data or {}).get("outputs", {"output": step.output}),
            "tokens": _coerce_int((step.data or {}).get("tokens", 0)),
            "inputTokens": _coerce_int((step.data or {}).get("inputTokens", 0)),
            "outputTokens": _coerce_int((step.data or {}).get("outputTokens", 0)),
            "startedAt": (step.data or {}).get("startedAt", ""),
            "createdAt": format_datetime(step.created_at),
        }
        for step in steps
    ]
    return {
        "run": {
            **{
                "id": run.id,
                "workflowId": run.workflow_id,
                "workflowName": run.workflow_name,
                "invocationSource": run.invocation_source or "platform",
                "input": run.input,
                "output": run.output,
                "status": run.status,
                "currentStep": _infer_current_step(run.steps or []),
                "progress": _calculate_run_progress(run.steps or []),
                "model": run.model,
                "tokens": run.tokens,
                "durationMs": run.duration_ms,
                "createdAt": format_datetime(run.created_at),
                "approvalId": run.approval_id,
                "approvalStatus": run.approval_status,
                "approvalRequest": (run.checkpoint or {}).get("approvalRequest"),
                "artifacts": collect_workflow_run_artifacts(trace_steps),
            },
            **(
                {"traceSpans": run.trace_spans or [], "traceSummary": run.trace_summary or {}}
                if (run.trace_spans or run.trace_summary)
                else build_run_trace_payload(
                    trace_steps, run.input, run.output, run.status, run.duration_ms, run.model, run.tokens
                )
            ),
        },
        "steps": trace_steps,
    }


def _calculate_run_progress(steps: list[dict]) -> dict:
    return {
        "total": len(steps),
        "succeeded": len([step for step in steps if step.get("status") == "succeeded"]),
        "failed": len([step for step in steps if step.get("status") == "failed"]),
        "skipped": len([step for step in steps if step.get("status") == "skipped"]),
    }


def _infer_current_step(steps: list[dict]) -> str | None:
    if not steps:
        return None
    failed = next((step for step in steps if step.get("status") == "failed"), None)
    return (failed or steps[-1]).get("nodeId")


def _infer_workflow_name(prompt: str) -> str:
    """从用户 prompt 推断工作流名称（取前 20 字符，去掉尾部标点）。"""
    import re

    text = prompt.strip()
    if not text:
        return "智能工作流"
    # 去掉首尾标点和空白
    text = re.sub(r"^[\s，,。.！!？?、；;：:]+", "", text)
    text = re.sub(r"[\s，,。.！!？?、；;：:]+$", "", text)
    # 截断到 20 字符
    if len(text) > 20:
        text = text[:20].rsplit("，", 1)[0].rsplit(" ", 1)[0]
    return text + "工作流" if text else "智能工作流"


_GENERIC_WORKFLOW_NAME_PREFIXES = (
    "空白工作流",
    "智能工作流",
    "未命名工作流",
)

_NODE_TYPE_LABELS = {
    "start": "接收输入",
    "end": "返回结果",
    "llm": "大模型处理",
    "agent": "智能体处理",
    "classifier": "意图分类",
    "condition": "条件判断",
    "loop": "循环处理",
    "iteration": "迭代处理",
    "template": "模板生成",
    "code": "代码处理",
    "api": "调用接口",
    "webhook": "接收 Webhook",
    "tool": "调用工具",
    "search": "联网查询",
    "knowledge": "检索知识库",
    "file": "处理文件",
    "file-parser": "解析文件",
    "notify": "发送通知",
    "slack": "发送 Slack 消息",
    "gmail": "发送邮件",
    "wecom": "发送企业微信消息",
    "discord": "发送 Discord 消息",
}


def _is_generic_workflow_name(name: str | None) -> bool:
    value = (name or "").strip()
    return not value or any(
        value == prefix or value.startswith(f"{prefix} ") for prefix in _GENERIC_WORKFLOW_NAME_PREFIXES
    )


def _clean_label(value: object, fallback: str = "") -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+", " ", text)
    return text[:24] if text else fallback


def _node_label(node: dict) -> str:
    node_type = str(node.get("type") or "")
    title = _clean_label(node.get("title") or node.get("name"))
    type_label = _NODE_TYPE_LABELS.get(node_type, node_type or "节点")
    if title and title not in {"开始", "结束", node_type}:
        return title
    return type_label


def _infer_workflow_name_from_graph(workflow: dict) -> str:
    prompt = str(workflow.get("prompt") or "").strip()
    if prompt:
        return _infer_workflow_name(prompt)

    core_nodes = [node for node in workflow.get("nodes", []) if str(node.get("type") or "") not in {"start", "end"}]
    labels = [_node_label(node) for node in core_nodes[:2]]
    if labels:
        base = "与".join(labels)
        return (base if base.endswith("工作流") else f"{base}工作流")[:200]
    return "智能工作流"


def infer_workflow_description(workflow: dict) -> str:
    """Build a stable workflow purpose summary for future tool selection."""

    nodes = workflow.get("nodes", []) or []
    core_nodes = [node for node in nodes if str(node.get("type") or "") not in {"start", "end"}]
    if not core_nodes:
        prompt = _clean_label(workflow.get("prompt"), "用户输入")
        return f"接收{prompt}，按工作流配置处理后返回结果。"

    start_vars: list[str] = []
    for node in nodes:
        if str(node.get("type") or "") != "start":
            continue
        for item in (node.get("config") or {}).get("variables", []) or []:
            if not isinstance(item, dict):
                continue
            label = _clean_label(item.get("label") or start_variable_key(item))
            if label:
                start_vars.append(label)

    input_text = "、".join(start_vars[:3]) if start_vars else "用户输入"
    steps = "、".join(_node_label(node) for node in core_nodes[:4])
    if len(core_nodes) > 4:
        steps += "等步骤"
    return f"接收{input_text}，经过{steps}，输出处理结果。"[:200]


def enrich_workflow_metadata(workflow: dict) -> dict:
    """Apply deterministic name and description metadata before persistence."""

    if _is_generic_workflow_name(workflow.get("name")):
        workflow["name"] = _infer_workflow_name_from_graph(workflow)
    workflow["description"] = infer_workflow_description(workflow)
    return workflow


def create_blank_workflow(prompt: str) -> dict:
    """创建空白工作流（start + end），用于 tool calling 填充。"""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    wf_id = f"wf_{int(time.time() * 1000)}"
    return {
        "id": wf_id,
        "name": _infer_workflow_name(prompt),
        "description": f"根据需求生成：{prompt[:50]}",
        "prompt": prompt,
        "nodes": [
            {
                "id": "start",
                "type": "start",
                "title": "开始",
                "config": {"variables": [{"id": "query", "type": "paragraph", "label": "用户输入", "required": True}]},
                "position": {"x": 60, "y": 160},
                "enabled": True,
                "outputs": {},
                "data": {"category": "trigger"},
            },
            {
                "id": "end",
                "type": "end",
                "title": "结束",
                "config": {"outputs": [{"variable": "result", "value": "{{start.query}}"}]},
                "position": {"x": 540, "y": 160},
                "enabled": True,
                "outputs": {},
                "data": {"category": "output"},
            },
        ],
        "edges": [{"id": "e_start_end", "source": "start", "target": "end"}],
        "settings": {"manualReviewRequired": True},
        "createdAt": now,
        "updatedAt": now,
    }


# ── LLM 生成 ──────────────────────────────────────────────────

# ── 工作流执行 ────────────────────────────────────────────────


async def run_workflow(
    workflow_id: str,
    input_text: str,
    *,
    workspace_id: str,
    model_config=None,
    session: AsyncSession | None = None,
    target_node_id: str | None = None,
    idempotency_key: str | None = None,
    workflow_snapshot: dict | None = None,
    input_variables: dict[str, object] | None = None,
    actor_user_id: str | None = None,
    resume_checkpoint: dict | None = None,
    approved_approval_id: str | None = None,
    invocation_source: str = "platform",
    pinned_step_outputs: dict[str, str] | None = None,
    run_id: str | None = None,
    event_callback: WorkflowRunEventCallback | None = None,
) -> dict:
    if not idempotency_key:
        return await _run_workflow_uncached(
            workflow_id,
            input_text,
            workspace_id,
            model_config,
            session,
            target_node_id,
            workflow_snapshot,
            input_variables,
            actor_user_id,
            resume_checkpoint,
            approved_approval_id,
            invocation_source,
            pinned_step_outputs,
            run_id,
            event_callback,
        )

    cache_key = _run_idempotency_cache_key(
        workspace_id,
        workflow_id,
        input_text,
        target_node_id,
        idempotency_key,
    )
    future, is_owner = await _get_or_create_idempotency_entry(cache_key)
    if not is_owner:
        cached_result = await future
        result = _clone_run_result(cached_result)
        result["idempotentReplay"] = True
        return result

    try:
        result = await _run_workflow_uncached(
            workflow_id,
            input_text,
            workspace_id,
            model_config,
            session,
            target_node_id,
            workflow_snapshot,
            input_variables,
            actor_user_id,
            resume_checkpoint,
            approved_approval_id,
            invocation_source,
            pinned_step_outputs,
            run_id,
            event_callback,
        )
        result["idempotencyKey"] = idempotency_key
        result["idempotentReplay"] = False
        future.set_result(_clone_run_result(result))
        return result
    except Exception as error:
        if not future.done():
            future.set_exception(error)
        await _drop_idempotency_entry(cache_key)
        raise


async def record_cancelled_workflow_run(
    *,
    session: AsyncSession,
    run_id: str,
    workflow_id: str,
    workspace_id: str,
    input_text: str,
    actor_user_id: str | None = None,
    duration_ms: int = 0,
    reason: str = "client_disconnected",
    update_existing: bool = False,
) -> dict:
    """Persist a stream cancellation so it remains visible after refresh.

    Stream cancellation can interrupt execution before the normal final-write
    path.  This deliberately records a terminal, empty-step run rather than
    leaving an optimistic client-only run stuck in progress.

    ``update_existing``（worker 侧跨实例取消收口，V30-WP-03-4）：行已存在且
    仍未终态（入队时建的 queued 行）时改写为 cancelled；流式路径保持原语义
    ——行已存在即正常收尾已落库，完成结果不被取消覆盖。
    """
    repository = WorkflowRunRepository(session)
    existing = await repository.get(run_id, tenant_id=workspace_id)
    if existing is not None:
        if not update_existing or existing.status in _RUN_TERMINAL_STATUSES:
            return _workflow_run_row_payload(existing)

    workflow = await get_workflow_db(session, workflow_id, tenant_id=workspace_id)
    active_snapshot = _pop_active_run_snapshot(run_id)
    cancelled_steps = []
    for step in active_snapshot.get("steps", []):
        item = copy.deepcopy(step)
        if item.get("status") in {"running", "pending"}:
            item["status"] = "cancelled"
            item["error"] = item.get("error") or "用户已停止运行"
        cancelled_steps.append(item)
    payload = {
        "id": run_id,
        "workflowId": workflow_id,
        "workflowName": (workflow or {}).get("name", ""),
        "workflowHash": workflow_definition_hash(workflow) if workflow else None,
        "status": "cancelled",
        "input": input_text,
        "output": "",
        "steps": cancelled_steps,
        "currentStep": None,
        "progress": _calculate_run_progress(cancelled_steps),
        "model": "",
        "tokens": int(active_snapshot.get("totalTokens") or 0),
        "durationMs": max(0, int(duration_ms)),
        "actorUserId": actor_user_id,
        "invocationSource": "platform",
        "traceSpans": [],
        "traceSummary": {"spanCount": 0, "hasErrors": False},
        "checkpoint": {"cancelReason": reason},
    }
    if existing is not None:
        await repository.update_run(existing, payload)
        return payload
    await repository.create_with_steps(payload, tenant_id=workspace_id)
    return payload


async def record_workflow_run_paused(
    *,
    session: AsyncSession,
    run_id: str,
    workspace_id: str,
    resume_checkpoint: dict,
    input_text: str = "",
    actor_user_id: str | None = None,
    invocation_source: str = "queued",
) -> dict:
    """Persist a durable pause (V30-WP-03-4) so the run reads ``paused``.

    暂停不是终态：``steps`` 保留已完成步骤（进行中的一步丢弃，恢复后重跑），
    ``checkpoint`` 落暂停标记；续跑基准的单一事实源是队列行 ``payload["resume"]``
    （本函数不复制一份）。行不存在（演练/旁路入队）时按 update-or-create 补建。
    """
    repository = WorkflowRunRepository(session)
    existing = await repository.get(run_id, tenant_id=workspace_id)
    checkpoint = dict(resume_checkpoint or {})
    steps = copy.deepcopy(checkpoint.get("steps") or [])
    workflow = checkpoint.get("workflow") or {}
    payload = {
        "id": run_id,
        "workflowId": checkpoint.get("workflowId") or (existing.workflow_id if existing else ""),
        "workflowName": workflow.get("name", "") or (existing.workflow_name if existing else ""),
        "workflowHash": checkpoint.get("workflowHash") or None,
        "targetNodeId": checkpoint.get("targetNodeId") or None,
        "invocationSource": invocation_source,
        "input": input_text or (existing.input if existing else ""),
        "output": "",
        "status": "paused",
        "steps": steps,
        "currentStep": _infer_current_step(steps),
        "progress": _calculate_run_progress(steps),
        "model": "",
        "tokens": int(checkpoint.get("totalTokens") or 0),
        "durationMs": max(0, int(checkpoint.get("elapsedMs") or 0)),
        "actorUserId": actor_user_id if actor_user_id is not None else (existing.actor_user_id if existing else None),
        "traceSpans": [],
        "traceSummary": {"spanCount": 0, "hasErrors": False},
        "checkpoint": {
            "pauseReason": checkpoint.get("pauseReason") or "user_paused",
            "pausedAt": checkpoint.get("pausedAt") or "",
            "nextIndex": checkpoint.get("nextIndex", len(steps)),
        },
    }
    if existing is not None:
        await repository.update_run(existing, payload)
        return payload
    await repository.create_with_steps(payload, tenant_id=workspace_id)
    return payload


async def record_workflow_run_failure(
    *,
    session: AsyncSession,
    run_id: str,
    workspace_id: str,
    error: str,
) -> None:
    """执行器抛异常、未到引擎尾部持久化时（worker 路径）：把入队建的 run 行落 failed。

    终态行不覆盖——引擎已落 succeeded/failed 的结果优先。只改 status/output。"""
    repository = WorkflowRunRepository(session)
    existing = await repository.get(run_id, tenant_id=workspace_id)
    if existing is None or existing.status in _RUN_TERMINAL_STATUSES:
        return
    existing.status = "failed"
    existing.output = str(error)[:4000]
    await session.flush()


async def resume_workflow_run(
    *,
    session: AsyncSession,
    run_id: str,
    workspace_id: str,
    actor_user_id: str,
    approval_id: str,
    decision: str,
) -> dict:
    """Approve or reject one durable workflow write-action checkpoint.

    03-5（durable approval）：运行由队列持有时（队列行 queued 且带 wake_at 的审批等待），
    批准/拒绝只改调度态——批准清唤醒点重新入队，任一 worker 认领后经 checkpoint 续跑入口
    续跑；拒绝收口队列行。API 进程不执行工作流。无队列等待行（inprocess 模式）保持既有
    进程内续跑与惰性过期语义。
    """
    repository = WorkflowRunRepository(session)
    queue_repo = WorkflowRunQueueRepository(session)
    # 锁序 队列行 → run 行（与 03-4 lifecycle 请求路径、worker 收口同序）：等待行先锁，
    # 与并发的取消/暂停请求互斥；非队列持有的运行（inprocess 模式）无队列行，不产生锁
    queue_row = await queue_repo.get(run_id, workspace_id=workspace_id, for_update=True)
    run = await repository.get_for_update(run_id, tenant_id=workspace_id)
    if not run:
        raise ValueError("工作流运行记录不存在。")
    waiting_in_queue = is_approval_wait_row(queue_row)
    if run.status != WAITING_APPROVAL_STATUS or run.approval_status != "pending":
        if (
            (run.status == "expired" or run.approval_status == "expired")
            and queue_row is not None
            and queue_row.status == QUEUE_STATUS_EXPIRED
        ):
            # 03-5：队列侧已过期收口（worker 到期扫描）——拒绝续跑，端点留审计
            raise WorkflowApprovalExpiredError("审批已过期，运行已终止（expired），不能续跑。")
        raise ValueError("该工作流当前没有等待处理的审批。")
    if run.approval_id != approval_id:
        raise ValueError("审批凭证与当前工作流运行不匹配。")
    if run.actor_user_id and run.actor_user_id != actor_user_id:
        raise ValueError("只有发起该工作流的成员可以处理审批。")
    if queue_row is not None and queue_row.status == QUEUE_STATUS_LEASED:
        # 释放窗口（引擎已落 waiting_approval、worker 尚未收口释放）或 worker 正在重入执行：
        # 运行归队列所有——不得在 API 进程内续跑，稍后重试即落在等待行上
        raise QueueStatusError("运行正在由 worker 执行或收口审批等待，请稍后重试。")
    if run.approval_expires_at and run.approval_expires_at <= datetime.now(timezone.utc):
        if waiting_in_queue:
            # 03-5：到期未被扫描的窗口内来批——先按队列口径过期收口（含审计，随端点事务提交），
            # 再以拒绝续跑应答（inprocess 的惰性过期仍返回 expired 运行，语义不变）
            await expire_workflow_run_approval(
                session,
                run_id=run_id,
                workspace_id=workspace_id,
                fencing_token=int(queue_row.fencing_token or 0),
                channel="api",
            )
            raise WorkflowApprovalExpiredError("审批已过期，运行已终止（expired），不能续跑。")
        result = _workflow_run_row_payload(run, status="expired", approval_status="expired")
        await repository.update_run(run, result)
        result.pop("checkpoint", None)
        return result
    if decision not in {"approve", "reject"}:
        raise ValueError("审批决定只能是 approve 或 reject。")
    if decision == "reject":
        result = _workflow_run_row_payload(
            run,
            status="failed",
            approval_status="rejected",
            output="工作流写动作审批已拒绝。",
            error="工作流写动作审批已拒绝。",
        )
        await repository.update_run(run, result)
        if waiting_in_queue:
            # 03-5：队列等待行出队（cancelled），不再有 worker 认领续跑
            await queue_repo.cancel_wait(run_id, workspace_id=workspace_id, reason="approval rejected")
        result.pop("checkpoint", None)
        return result

    checkpoint = dict(run.checkpoint or {})
    if checkpoint.get("approvalKey") != run.approval_key:
        raise ValueError("工作流审批快照已失效，请重新运行工作流。")
    if waiting_in_queue:
        # 03-5：重新入队续跑——清唤醒点（立即可认领）、批准凭证随行；运行态 queued/approved，
        # 续跑结果由 worker 经引擎尾部持久化回落 run 行
        await queue_repo.clear_wake_at(run_id, workspace_id=workspace_id, approved_approval_id=approval_id)
        run.status = QUEUE_STATUS_QUEUED
        run.approval_status = "approved"
        await session.flush()
        return _workflow_run_row_payload(run, status=QUEUE_STATUS_QUEUED, approval_status="approved")
    from app.services.model_service import ModelConfigService

    model_config = await ModelConfigService(session).get_config(workspace_id)
    return await run_workflow(
        run.workflow_id,
        run.input,
        workspace_id=workspace_id,
        session=session,
        model_config=model_config,
        target_node_id=run.target_node_id,
        actor_user_id=actor_user_id,
        resume_checkpoint=checkpoint,
        approved_approval_id=approval_id,
    )


async def retry_workflow_run(
    *, session: AsyncSession, run_id: str, workspace_id: str, actor_user_id: str
) -> dict:
    repository = WorkflowRunRepository(session)
    run = await repository.get(run_id, tenant_id=workspace_id)
    if run is None:
        raise ValueError("工作流运行记录不存在。")
    queued = await WorkflowRunQueueRepository(session).get(run_id, workspace_id=workspace_id)
    if run.status == QUEUE_STATUS_OUTCOME_UNKNOWN or (
        queued is not None and (queued.payload or {}).get(OUTCOME_GUARD_KEY)
    ):
        raise ValueError(OUTCOME_UNKNOWN_OUTPUT)
    if run.status not in {"failed", "cancelled", "expired"}:
        raise ValueError("只有失败、已取消或已过期的运行可以重试。")
    from app.services.model_service import ModelConfigService

    model_config = await ModelConfigService(session).get_config(workspace_id)
    return await run_workflow(
        run.workflow_id,
        run.input,
        workspace_id=workspace_id,
        session=session,
        model_config=model_config,
        target_node_id=run.target_node_id,
        actor_user_id=actor_user_id,
        invocation_source="retry",
    )


def _workflow_run_row_payload(
    run,
    *,
    status: str,
    approval_status: str,
    output: str | None = None,
    error: str | None = None,
) -> dict:
    return {
        "id": run.id,
        "workflowId": run.workflow_id,
        "workflowName": run.workflow_name,
        "workflowHash": run.workflow_hash or "",
        "targetNodeId": run.target_node_id or "",
        "status": status,
        "input": run.input,
        "output": output if output is not None else run.output,
        "steps": run.steps or [],
        "currentStep": len(run.steps or []),
        "progress": _calculate_run_progress(run.steps or []),
        "model": run.model,
        "tokens": run.tokens,
        "durationMs": run.duration_ms,
        "createdAt": run.created_at.isoformat() if run.created_at else "",
        "actorUserId": run.actor_user_id,
        "approvalId": run.approval_id,
        "approvalStatus": approval_status,
        "approvalKey": run.approval_key,
        "approvalExpiresAt": run.approval_expires_at,
        "error": error or "",
    }


async def _run_workflow_uncached(
    workflow_id: str,
    input_text: str,
    workspace_id: str,
    model_config=None,
    session: AsyncSession | None = None,
    target_node_id: str | None = None,
    workflow_snapshot: dict | None = None,
    input_variables: dict[str, object] | None = None,
    actor_user_id: str | None = None,
    resume_checkpoint: dict | None = None,
    approved_approval_id: str | None = None,
    invocation_source: str = "platform",
    pinned_step_outputs: dict[str, str] | None = None,
    run_id: str | None = None,
    event_callback: WorkflowRunEventCallback | None = None,
) -> dict:
    """执行工作流：按执行计划运行各节点。"""
    run_id = str(run_id or (resume_checkpoint or {}).get("runId") or f"wfr_{int(time.time() * 1000)}")
    await _acquire_workflow_run_slot(workflow_id)
    task = asyncio.current_task()
    if task is not None:
        _ACTIVE_RUN_TASKS[run_id] = (workspace_id, task)
    try:
        return await _run_workflow_with_slot(
            workflow_id,
            input_text,
            workspace_id,
            model_config,
            session,
            target_node_id,
            workflow_snapshot,
            input_variables,
            actor_user_id,
            resume_checkpoint,
            approved_approval_id,
            invocation_source,
            pinned_step_outputs,
            run_id,
            event_callback,
        )
    finally:
        active = _ACTIVE_RUN_TASKS.get(run_id)
        if active and active[1] is task:
            _ACTIVE_RUN_TASKS.pop(run_id, None)
        await _release_workflow_run_slot(workflow_id)


async def _run_workflow_with_slot(
    workflow_id: str,
    input_text: str,
    workspace_id: str,
    model_config=None,
    session: AsyncSession | None = None,
    target_node_id: str | None = None,
    workflow_snapshot: dict | None = None,
    input_variables: dict[str, object] | None = None,
    actor_user_id: str | None = None,
    resume_checkpoint: dict | None = None,
    approved_approval_id: str | None = None,
    invocation_source: str = "platform",
    pinned_step_outputs: dict[str, str] | None = None,
    run_id: str | None = None,
    event_callback: WorkflowRunEventCallback | None = None,
) -> dict:
    checkpoint = resume_checkpoint or {}
    workflow = (
        copy.deepcopy(checkpoint.get("workflow") or workflow_snapshot)
        if (checkpoint or workflow_snapshot)
        else (
            await get_workflow_db(session, workflow_id, tenant_id=workspace_id)
            if session
            else get_workflow(workflow_id)
        )
    )
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")

    # The publication gate hashes the persisted definition. Runtime-only
    # compatibility repairs must not change the version identity of a run.
    source_workflow_hash = workflow_definition_hash(workflow)
    workflow = _repair_missing_branch_handles(workflow)
    started_at = float(checkpoint.get("startedAt") or time.time())
    steps = list(checkpoint.get("steps") or [])
    step_outputs: dict[str, str] = dict(checkpoint.get("stepOutputs") or {})
    if target_node_id and pinned_step_outputs:
        step_outputs.update(
            {str(node_id): str(output) for node_id, output in pinned_step_outputs.items() if str(node_id).strip()}
        )
    variables = dict(checkpoint.get("variables") or build_initial_variables(input_text))
    if input_variables:
        variables.update(input_variables)
    # Start defaults are fallbacks. Runtime input must win when provided.
    for node in workflow.get("nodes", []):
        if node.get("type") in ("start", "webhook"):
            sv = (node.get("config") or {}).get("variables", [])
            if isinstance(sv, list):
                for item in sv:
                    if isinstance(item, dict):
                        vid = start_variable_key(item)
                        dv = item.get("default", item.get("defaultValue", ""))
                        if vid and variables.get(vid) in (None, "") and dv not in (None, ""):
                            variables[vid] = dv
    total_tokens = int(checkpoint.get("totalTokens") or 0)
    active_edge_ids: set[str] = set(checkpoint.get("activeEdgeIds") or [])
    error_branch_taken: list[str] = list(checkpoint.get("errorBranchTaken") or [])
    start_index = int(checkpoint.get("nextIndex") or 0)
    run_id = str(run_id or checkpoint.get("runId") or f"wfr_{int(time.time() * 1000)}")
    approval_granted = bool(approved_approval_id and checkpoint.get("approvalId") == approved_approval_id)

    def _snapshot(current_step: dict | None = None) -> None:
        # 活动运行快照（取消保留的既有机制）在每个步骤边界刷新，并携带续跑基准：
        # 暂停/取消中止后 worker 由此得到「已完成步骤 + 输出 + 路由态 + 下一节点」。
        _store_active_run_snapshot(
            run_id,
            steps=steps,
            current_step=current_step,
            total_tokens=total_tokens,
            resume_state={
                "stepOutputs": step_outputs,
                "variables": variables,
                "activeEdgeIds": active_edge_ids,
                "errorBranchTaken": error_branch_taken,
                "nextIndex": len(steps),
                "startedAt": started_at,
                "workflowId": workflow_id,
                "workflowHash": source_workflow_hash,
                "targetNodeId": target_node_id or "",
                "workflow": workflow,
            },
        )

    _snapshot()

    registry = create_default_node_registry()
    planner = GraphPlanner(registry)
    if target_node_id:
        # 单节点测试只关心目标节点自身的能力。不要因为工作流中其他
        # 节点/连线尚未配置完成而阻断测试；同时不把上游节点自动带入执行。
        target_node = next(
            (node for node in workflow.get("nodes", []) if node.get("id") == target_node_id),
            None,
        )
        if target_node is None:
            raise WorkflowValidationError(f"目标节点 {target_node_id} 不存在")
        plan = planner.build_plan([target_node], [], target_node_id)
    else:
        # 完整流程运行仍必须通过完整的工作流合法性校验。
        validate_workflow_for_persistence(workflow)
        plan = planner.build_plan(workflow["nodes"], workflow["edges"], None)
    logger.info(
        "Running workflow: id=%s name=%s nodes=%d edges=%d target=%s inputLen=%d model=%s",
        workflow_id,
        workflow.get("name"),
        len(plan.nodes),
        len(plan.edges),
        target_node_id or "all",
        len(input_text or ""),
        model_config.model if model_config else "mock",
    )
    logger.info(
        "Workflow plan ready: id=%s orderedNodes=%s",
        workflow_id,
        [node.get("id") for node in plan.nodes],
    )

    for i, node in enumerate(plan.nodes):
        if i < start_index:
            continue
        node_id = node["id"]
        if not _node_should_run(node_id, node, plan.incoming_edges, active_edge_ids):
            logger.info(
                "Workflow node skipped: workflow=%s node=%s title=%s type=%s activeEdges=%s",
                workflow_id,
                node_id,
                node.get("title"),
                node.get("type"),
                sorted(active_edge_ids),
            )
            steps.append(
                {
                    "nodeId": node_id,
                    "title": node["title"],
                    "type": node["type"],
                    "status": "skipped",
                    "output": "未命中当前执行路径，节点已跳过。",
                    "inputs": {},
                    "outputs": {},
                    "error": "",
                    "durationMs": 0,
                    "executionOrder": i,
                }
            )
            await _emit_run_event(event_callback, "node_skipped", copy.deepcopy(steps[-1]))
            _snapshot()
            continue

        logger.info(
            "Workflow node start: workflow=%s order=%d/%d node=%s title=%s type=%s"
            " upstream=%s downstream=%s timeout=%s retries=%s",
            workflow_id,
            i + 1,
            len(plan.nodes),
            node_id,
            node.get("title"),
            node.get("type"),
            [edge["source"] for edge in plan.incoming_edges.get(node_id, [])],
            [edge["target"] for edge in plan.outgoing_edges.get(node_id, [])],
            _node_timeout_seconds(node),
            _node_retry_count(node),
        )
        handler = registry.get(node["type"])
        if not handler:
            raise ValueError(f"节点 {node['title']} 的类型 {node['type']} 暂无后端执行器。")
        execution_workflow = {**workflow, "nodes": plan.nodes, "edges": plan.edges}
        node_inputs = build_node_inputs(
            node=node,
            workflow=execution_workflow,
            user_input=input_text,
            step_outputs=step_outputs,
            variables=variables,
        )
        context = NodeExecutionContext(
            node=node,
            workflow=execution_workflow,
            user_input=input_text,
            step_outputs=step_outputs,
            variables=variables,
            inputs=node_inputs,
            model_config=model_config,
            session=session,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            workflow_approval_granted=approval_granted,
        )
        approval = await _workflow_action_approval(context, handler)
        approval_matches = bool(
            approval_granted and (
                (approval and approval["approvalKey"] == checkpoint.get("approvalKey"))
                or (node.get("type") == "agent" and checkpoint.get("agentNodeId") == node_id)
            )
        )
        if approval and not approval_matches:
            paused_result = await _pause_workflow_for_approval(
                session=session,
                workflow=workflow,
                workflow_id=workflow_id,
                workspace_id=workspace_id,
                workflow_hash=source_workflow_hash,
                input_text=input_text,
                target_node_id=target_node_id,
                actor_user_id=actor_user_id,
                steps=steps,
                step_outputs=step_outputs,
                variables=variables,
                active_edge_ids=active_edge_ids,
                error_branch_taken=error_branch_taken,
                total_tokens=total_tokens,
                started_at=started_at,
                next_index=i,
                run_id=run_id,
                approval=approval,
            )
            _pop_active_run_snapshot(run_id)
            return paused_result
        context.workflow_approval_granted = approval_matches
        step_started_at = time.time()
        step_started_at_iso = _current_node_time_iso()
        await _emit_run_event(
            event_callback,
            "node_started",
            {
                "nodeId": node_id,
                "title": node["title"],
                "type": node["type"],
                "executionOrder": i,
                "startedAt": step_started_at_iso,
            },
        )
        if checkpoint.get("agentNodeId") == node_id and checkpoint.get("agentResumeSnapshot"):
            node_inputs["agentResumeSnapshot"] = checkpoint["agentResumeSnapshot"]
            node_inputs["approvedAgentToolKey"] = checkpoint.get("approvalKey")
        _snapshot(
            current_step={
                "nodeId": node_id,
                "title": node["title"],
                "type": node["type"],
                "status": "running",
                "output": "",
                "inputs": _visible_step_inputs(node_inputs),
                "outputs": {},
                "error": "",
                "tokens": 0,
                "startedAt": step_started_at_iso,
                "durationMs": 0,
            },
        )
        timeout_seconds = _node_timeout_seconds(node)
        guard = _QUEUED_HTTP_GUARD.get()
        guarded_http = (
            guard is not None and guard.run_id == run_id and node["type"] == "api"
            and str((node.get("config") or {}).get("method", "GET")).upper() not in {"GET", "HEAD", "OPTIONS"}
        )
        if guarded_http:
            assert guard is not None
            # This commit is deliberately before the handler, never an asynchronous event callback.
            await guard.mark_dispatch()
            guard.crossed = True
            # Suppress retries in both layers, plus HTTP redirects which could re-send the write.
            context = replace(context, disallow_http_replay=True)
        retry_count = 0 if guarded_http else _node_retry_count(node)
        retry_delay_ms = _node_retry_delay_ms(node)
        attempt_count = retry_count + 1
        last_error = ""
        for attempt in range(1, attempt_count + 1):
            try:
                node_result = await asyncio.wait_for(handler.execute(context), timeout=timeout_seconds)
                if node_result.status != "failed" or attempt == attempt_count:
                    break
                last_error = node_result.error or node_result.output or "节点执行失败。"
            except asyncio.TimeoutError:
                timeout_label = _format_timeout_seconds(timeout_seconds)
                last_error = (
                    f"节点「{node.get('title') or node_id}」执行超时：超过 {timeout_label} 秒未完成。"
                    "请检查节点配置、外部服务状态，或调大 timeoutSeconds。"
                )
                node_result = NodeExecutionResult(
                    status="failed",
                    output=last_error,
                    inputs={
                        **node_inputs,
                        "timeoutSeconds": timeout_seconds,
                        "attempt": attempt,
                        "maxAttempts": attempt_count,
                    },
                    outputs={
                        "output": last_error,
                        "timeout": True,
                        "timeoutSeconds": timeout_seconds,
                        "attempt": attempt,
                        "maxAttempts": attempt_count,
                    },
                    error=last_error,
                )
            except Exception as error:
                last_error = (
                    f"节点「{node.get('title') or node_id}」执行失败：{str(error)[:200]}。"
                    "请检查节点配置或外部服务状态。"
                )
                node_result = NodeExecutionResult(
                    status="failed",
                    output=last_error,
                    inputs={
                        **node_inputs,
                        "attempt": attempt,
                        "maxAttempts": attempt_count,
                    },
                    outputs={
                        "output": last_error,
                        "exception": type(error).__name__,
                        "attempt": attempt,
                        "maxAttempts": attempt_count,
                    },
                    error=last_error,
                )
            if attempt < attempt_count:
                logger.warning(
                    "Node execution failed, retrying: workflow=%s node=%s attempt=%s/%s error=%s",
                    workflow_id,
                    node_id,
                    attempt,
                    attempt_count,
                    last_error,
                )
                if retry_delay_ms > 0:
                    await asyncio.sleep(retry_delay_ms / 1000)
        if guarded_http and node_result.status != "succeeded":
            # A timeout or provider error does not prove the side effect did not occur.
            raise QueueStatusError(OUTCOME_UNKNOWN_OUTPUT)
        agent_approval_requests = (
            node_result.outputs.get("approvalRequests") if isinstance(node_result.outputs, dict) else None
        )
        if agent_approval_requests:
            request = agent_approval_requests[0]
            approval = {
                "nodeId": node_id,
                "tool": str(request.get("tool") or "agent_tool"),
                "title": f"{node.get('title') or 'Agent'} 请求执行工具",
                "description": f"智能体准备调用 {request.get('tool') or '工具'}，批准后从当前步骤继续。",
                "arguments": dict(request.get("arguments") or {}),
                "approvalKey": str(request.get("approvalKey") or ""),
            }
            paused_result = await _pause_workflow_for_approval(
                session=session,
                workflow=workflow,
                workflow_id=workflow_id,
                workspace_id=workspace_id,
                workflow_hash=source_workflow_hash,
                input_text=input_text,
                target_node_id=target_node_id,
                actor_user_id=actor_user_id,
                steps=steps,
                step_outputs=step_outputs,
                variables=variables,
                active_edge_ids=active_edge_ids,
                error_branch_taken=error_branch_taken,
                total_tokens=total_tokens,
                started_at=started_at,
                next_index=i,
                run_id=run_id,
                approval=approval,
                agent_resume_snapshot=node_result.outputs.get("resumeSnapshot"),
            )
            _pop_active_run_snapshot(run_id)
            return paused_result
        if retry_count > 0:
            if not node_result.inputs:
                node_result.inputs = {}
            if not node_result.outputs:
                node_result.outputs = {}
            node_result.inputs.setdefault("attempts", attempt)
            node_result.inputs.setdefault("maxAttempts", attempt_count)
            node_result.outputs.setdefault("attempts", attempt)
            node_result.outputs.setdefault("maxAttempts", attempt_count)
            node_result.outputs.setdefault("retried", attempt > 1)
        step_duration_ms = int((time.time() - step_started_at) * 1000)
        approval_granted = False
        result = node_result.to_step_output()
        output = result["output"]
        if result.get("status") == "failed":
            # 失败节点只路由到显式声明的错误分支（sourceHandle == "error"），
            # 成功出边一律不激活；没有 error 出边时该分支自然终止，
            # 运行最终按“未处理失败”判为 failed。
            has_error_branch = any(edge.get("sourceHandle") == "error" for edge in plan.outgoing_edges.get(node_id, []))
            _activate_error_edges_only(node_id, plan.outgoing_edges, active_edge_ids)
            if has_error_branch:
                error_branch_taken.append(node_id)
        else:
            _activate_outgoing_edges(node_id, plan.outgoing_edges, active_edge_ids, result.get("selectedHandles"))
        step_tokens = _step_token_count(result)
        total_tokens += step_tokens

        step_inputs = _visible_step_inputs(result.get("inputs")) or _visible_step_inputs(node_inputs)

        step_outputs_structured = result.get("outputs") or {
            "output": output,
            "selectedHandles": sorted(result["selectedHandles"]) if result.get("selectedHandles") else [],
        }

        # 存储结构化输出为 JSON，使 render_template 能解析 node.field 路径
        # 例如 condition 节点引用 knowledge.documents、start.user_input 等
        extra_fields = {
            k: v
            for k, v in step_outputs_structured.items()
            if k not in ("output", "selectedHandles") and v not in (None, "", [], {})
        }
        if extra_fields:
            import json as _json

            step_outputs[node_id] = _json.dumps(step_outputs_structured, ensure_ascii=False, default=str)
        else:
            step_outputs[node_id] = output

        steps.append(
            {
                "nodeId": node_id,
                "title": node["title"],
                "type": node["type"],
                "status": result.get("status", "succeeded"),
                "output": output,
                "inputs": step_inputs,
                "outputs": step_outputs_structured,
                "error": result.get("error") or "",
                "tokens": step_tokens,
                "inputTokens": _coerce_int(step_outputs_structured.get("inputTokens")),
                "outputTokens": _coerce_int(step_outputs_structured.get("outputTokens")),
                "startedAt": step_started_at_iso,
                "durationMs": step_duration_ms,
                "executionOrder": i,
            }
        )
        await _emit_run_event(
            event_callback,
            "node_failed" if result.get("status") == "failed" else "node_completed",
            copy.deepcopy(steps[-1]),
        )
        _snapshot()
        if result.get("status") == "failed":
            logger.warning(
                "Workflow node failed: workflow=%s node=%s title=%s durationMs=%d error=%s inputs=%s outputs=%s",
                workflow_id,
                node_id,
                node.get("title"),
                step_duration_ms,
                safe_log_preview(result.get("error") or output),
                safe_log_preview(step_inputs),
                safe_log_preview(step_outputs_structured),
            )
        else:
            logger.info(
                "Workflow node done: workflow=%s node=%s title=%s status=%s durationMs=%d selectedHandles=%s output=%s",
                workflow_id,
                node_id,
                node.get("title"),
                result.get("status", "succeeded"),
                step_duration_ms,
                sorted(result["selectedHandles"]) if result.get("selectedHandles") else [],
                safe_log_preview(output),
            )

    if target_node_id:
        final_output = step_outputs.get(target_node_id, "")
    else:
        succeeded_steps = [step for step in steps if step["status"] == "succeeded"]
        final_output = succeeded_steps[-1]["output"] if succeeded_steps else ""
    duration_ms = int((time.time() - started_at) * 1000)
    failed_node_ids = {step["nodeId"] for step in steps if step.get("status") == "failed"}
    # 失败被 error 分支接住的视为已处理；只有未处理失败才把整次运行判为 failed。
    unhandled_failures = [node_id for node_id in failed_node_ids if node_id not in set(error_branch_taken)]
    status = "failed" if unhandled_failures else "succeeded"

    result = {
        "id": run_id,
        "workflowId": workflow_id,
        "workflowName": workflow["name"],
        "workflowHash": source_workflow_hash,
        "targetNodeId": target_node_id or "",
        "invocationSource": invocation_source,
        "status": status,
        "input": input_text,
        "output": final_output,
        "steps": steps,
        "currentStep": _infer_current_step(steps),
        "progress": _calculate_run_progress(steps),
        "model": model_config.model if model_config else "mock",
        "tokens": total_tokens,
        "durationMs": duration_ms,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "actorUserId": actor_user_id,
        "approvalStatus": "approved" if approved_approval_id else None,
        "errorBranchTaken": error_branch_taken,
        "unhandledFailures": unhandled_failures,
        "artifacts": collect_workflow_run_artifacts(steps),
    }
    if session:
        await _lock_guarded_result(run_id)
        repository = WorkflowRunRepository(session)
        existing = await repository.get(run_id, tenant_id=workspace_id)
        if existing:
            await repository.update_run(existing, result)
        else:
            await repository.create_with_steps(result, tenant_id=workspace_id)
    _pop_active_run_snapshot(run_id)
    logger.info(
        "Workflow run finished: id=%s run=%s source=%s status=%s steps=%d durationMs=%d tokens=%d output=%s",
        workflow_id,
        result["id"],
        invocation_source,
        status,
        len(steps),
        duration_ms,
        total_tokens,
        safe_log_preview(final_output),
    )
    return result


async def _workflow_action_approval(context: NodeExecutionContext, handler) -> dict | None:
    """Resolve approval metadata for explicit review and guarded tool nodes."""
    node_type = context.node.get("type")
    if node_type == "human_approval":
        config = handler.resolved_config(context)
        title = str(config.get("title") or context.node.get("title") or "请确认后继续").strip()
        message = str(config.get("message") or "请确认是否继续执行后续步骤。").strip()
        arguments = {
            "nodeId": str(context.node.get("id") or ""),
            "message": message,
        }
        return {
            "nodeId": arguments["nodeId"],
            "tool": "human_approval",
            "title": title,
            "description": message,
            "arguments": arguments,
            "approvalKey": approval_key("human_approval", arguments),
        }

    if node_type != "tool" or context.session is None:
        return None
    from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
    from app.core.nodes.handlers._tool import ToolNodeHandler

    if not isinstance(handler, ToolNodeHandler):
        return None
    config = handler.resolved_config(context)
    tool_name = str(config.get("tool") or config.get("toolName") or "").strip()
    if not tool_name:
        return None
    registry = await load_agent_tool_registry(
        session=context.session,
        workspace_id=context.workspace_id,
        actor_user_id=context.actor_user_id,
    )
    definition = registry.get(tool_name)
    if not definition or definition.params.get("approvalMode") != "always":
        return None
    arguments = handler._build_payload(config, context)
    arguments.pop("actor_user_id", None)
    return {
        "nodeId": str(context.node.get("id") or ""),
        "tool": tool_name,
        "title": definition.title,
        "description": definition.description,
        "arguments": arguments,
        "approvalKey": approval_key(tool_name, arguments),
    }


async def _pause_workflow_for_approval(
    *,
    session: AsyncSession | None,
    workflow: dict,
    workflow_id: str,
    workspace_id: str,
    workflow_hash: str,
    input_text: str,
    target_node_id: str | None,
    actor_user_id: str | None,
    steps: list[dict],
    step_outputs: dict[str, str],
    variables: dict,
    active_edge_ids: set[str],
    error_branch_taken: list[str],
    total_tokens: int,
    started_at: float,
    next_index: int,
    run_id: str,
    approval: dict,
    agent_resume_snapshot: dict | None = None,
) -> dict:
    if session is None:
        raise ValueError("工作流写动作审批需要数据库会话。")
    approval_id = f"wa_{int(time.time() * 1000)}_{uuid.uuid4().hex[:10]}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=DEFAULT_APPROVAL_TIMEOUT_MINUTES)
    checkpoint = {
        "runId": run_id,
        "workflow": copy.deepcopy(workflow),
        "workflowHash": workflow_hash,
        "input": input_text,
        "targetNodeId": target_node_id or "",
        "actorUserId": actor_user_id,
        "steps": steps,
        "stepOutputs": step_outputs,
        "variables": variables,
        "activeEdgeIds": sorted(active_edge_ids),
        "errorBranchTaken": error_branch_taken,
        "totalTokens": total_tokens,
        "startedAt": started_at,
        "nextIndex": next_index,
        "approvalId": approval_id,
        "approvalKey": approval["approvalKey"],
        "approvalRequest": {
            "approvalId": approval_id,
            "nodeId": approval["nodeId"],
            "tool": approval["tool"],
            "title": approval["title"],
            "description": approval["description"],
            "arguments": approval["arguments"],
            "expiresAt": expires_at.isoformat(),
        },
    }
    if agent_resume_snapshot:
        checkpoint["agentNodeId"] = approval["nodeId"]
        checkpoint["agentResumeSnapshot"] = agent_resume_snapshot
    result = {
        "id": run_id,
        "workflowId": workflow_id,
        "workflowName": workflow.get("name", ""),
        "workflowHash": workflow_hash,
        "targetNodeId": target_node_id or "",
        "status": "waiting_approval",
        "input": input_text,
        "output": "工作流已暂停，等待批准后继续。",
        "steps": steps,
        "currentStep": len(steps) + 1,
        "progress": _calculate_run_progress(steps),
        "model": "",
        "tokens": total_tokens,
        "durationMs": int((time.time() - started_at) * 1000),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "actorUserId": actor_user_id,
        "approvalId": approval_id,
        "approvalStatus": "pending",
        "approvalKey": approval["approvalKey"],
        "approvalExpiresAt": expires_at,
        "approvalRequest": {
            "approvalId": approval_id,
            "approvalKey": approval["approvalKey"],
            "nodeId": approval["nodeId"],
            "tool": approval["tool"],
            "title": approval["title"],
            "description": approval["description"],
            "arguments": approval["arguments"],
            "expiresAt": expires_at.isoformat(),
        },
        "checkpoint": checkpoint,
    }
    await _lock_guarded_result(run_id)
    repository = WorkflowRunRepository(session)
    existing = await repository.get(run_id, tenant_id=workspace_id)
    if existing:
        await repository.update_run(existing, result)
    else:
        await repository.create_with_steps(result, tenant_id=workspace_id)
    result.pop("checkpoint", None)
    return result


def _topological_sort(nodes: list[dict], edges: list[dict]) -> list[dict]:
    """拓扑排序节点（保证上游先执行）。"""
    node_map = {n["id"]: n for n in nodes}
    in_degree: dict[str, int] = {n["id"]: 0 for n in nodes}
    children: dict[str, list[str]] = {n["id"]: [] for n in nodes}

    for e in edges:
        src, tgt = e.get("source"), e.get("target")
        if src in in_degree and tgt in in_degree:
            in_degree[tgt] += 1
            children[src].append(tgt)

    queue = [nid for nid, deg in in_degree.items() if deg == 0]
    result = []
    while queue:
        nid = queue.pop(0)
        result.append(node_map[nid])
        for child in children[nid]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    for nid, node in node_map.items():
        if nid not in [n["id"] for n in result]:
            result.append(node)

    return result


def _collect_required_node_ids(nodes: list[dict], edges: list[dict], target_node_id: str | None) -> set[str]:
    node_ids = {node["id"] for node in nodes}
    if not target_node_id or target_node_id not in node_ids:
        return node_ids

    required = {target_node_id}
    reverse_edges: dict[str, list[str]] = {}
    for edge in edges:
        reverse_edges.setdefault(edge["target"], []).append(edge["source"])

    stack = [target_node_id]
    while stack:
        current = stack.pop()
        for parent in reverse_edges.get(current, []):
            if parent not in required:
                required.add(parent)
                stack.append(parent)
    return required


def _group_edges_by_target(edges: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for edge in edges:
        grouped.setdefault(edge["target"], []).append(edge)
    return grouped


def _group_edges_by_source(edges: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for edge in edges:
        grouped.setdefault(edge["source"], []).append(edge)
    return grouped


def _node_should_run(
    node_id: str, node: dict, incoming_edges: dict[str, list[dict]], active_edge_ids: set[str]
) -> bool:
    if not node.get("enabled", True):
        return False
    incoming = incoming_edges.get(node_id, [])
    if not incoming:
        return True
    return any(edge["id"] in active_edge_ids for edge in incoming)


def _visible_step_inputs(inputs: object) -> dict:
    if not isinstance(inputs, dict):
        return {}
    display_inputs = inputs.get("displayInputs")
    return display_inputs if isinstance(display_inputs, dict) else {}


def _step_token_count(result: dict) -> int:
    outputs = result.get("outputs")
    if isinstance(outputs, dict):
        token_value = outputs.get("tokens")
        try:
            return max(0, int(token_value or 0))
        except (TypeError, ValueError):
            return 0
    return 0


def _coerce_int(value: object) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _current_node_time_iso() -> str:
    try:
        return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 3)


def _activate_outgoing_edges(
    node_id: str,
    outgoing_edges: dict[str, list[dict]],
    active_edge_ids: set[str],
    selected_handles: set[str] | None = None,
):
    for edge in outgoing_edges.get(node_id, []):
        handle = edge.get("sourceHandle")
        if selected_handles is not None and handle and handle not in selected_handles:
            continue
        active_edge_ids.add(edge["id"])


def _activate_error_edges_only(
    node_id: str,
    outgoing_edges: dict[str, list[dict]],
    active_edge_ids: set[str],
):
    """失败节点只激活显式声明的错误分支，成功出边保持未激活。"""
    for edge in outgoing_edges.get(node_id, []):
        if edge.get("sourceHandle") == "error":
            active_edge_ids.add(edge["id"])


def _get_upstream_output(node_id: str, step_outputs: dict, edges: list[dict]) -> str:
    """获取节点所有上游输出。"""
    upstream_ids = [e["source"] for e in edges if e["target"] == node_id]
    return "\n\n".join(filter(None, [step_outputs.get(sid, "") for sid in upstream_ids]))


def _render_template(
    template: object, user_input: str, step_outputs: dict[str, str], variables: dict[str, object]
) -> str:
    if not isinstance(template, str):
        return "" if template is None else str(template)

    context: dict[str, object] = {
        "input": user_input,
        "query": user_input,
        "prev": {"output": ""},
        **variables,
    }
    for node_id, output in step_outputs.items():
        node_context: dict[str, object] = {"output": output}
        if isinstance(output, str):
            try:
                parsed_output = json.loads(output)
            except Exception:
                parsed_output = None
            if isinstance(parsed_output, dict):
                node_context.update(parsed_output)
        context[node_id] = node_context

    def replace(match: re.Match[str]) -> str:
        path = match.group(1).strip()
        value = _resolve_path(context, path)
        return "" if value is None else str(value)

    rendered = re.sub(r"\{\{\s*([^}]+)\s*\}\}", replace, template)
    return re.sub(r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}(?!\})", replace, rendered)


def _resolve_path(data: object, path: str) -> object:
    current = data
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            current = getattr(current, part, None)
        if current is None:
            return None
    return current


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"1", "true", "yes", "on", "enabled"}
    return bool(value)


def _parse_json_like(value: object) -> object | None:
    if isinstance(value, str) and value.strip():
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    if isinstance(value, (dict, list)):
        return value
    return None


def _build_llm_messages(
    node: dict,
    config: dict,
    user_input: str,
    upstream: str,
    step_outputs: dict[str, str],
    variables: dict[str, object],
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    system_prompt = config.get("systemPrompt")
    if system_prompt:
        messages.insert(
            0, {"role": "system", "content": _render_template(str(system_prompt), user_input, step_outputs, variables)}
        )

    context_text = ""
    context_config = config.get("context") if isinstance(config.get("context"), dict) else {}
    if _truthy(config.get("contextEnabled") or context_config.get("enabled")):
        selector = config.get("contextVariable") or context_config.get("variable_selector") or ""
        if isinstance(selector, list):
            selector = ".".join(str(item) for item in selector if item)
        context_text = _render_template(str(selector), user_input, step_outputs, variables).strip()

    user_parts = [f"用户输入：{user_input}"]
    if upstream:
        user_parts.append(f"上游输出：\n{upstream}")
    if context_text:
        user_parts.append(f"上下文：\n{context_text}")
    if not messages:
        messages.append({"role": "system", "content": f"你是千智工作流节点「{node['title']}」。"})
    messages.append({"role": "user", "content": "\n\n".join(user_parts)})
    return messages


def _evaluate_condition(
    config: dict, user_input: str, step_outputs: dict[str, str], variables: dict[str, object]
) -> bool:
    conditions = config.get("conditions")
    if isinstance(conditions, list) and conditions:
        results = []
        for item in conditions:
            if not isinstance(item, dict):
                continue
            variable_name = item.get("variable") or item.get("left")
            left = (
                _render_template("{{" + str(variable_name) + "}}", user_input, step_outputs, variables)
                if variable_name
                else ""
            )
            right = _render_template(item.get("value", ""), user_input, step_outputs, variables)
            operator = str(item.get("operator", "equals"))
            results.append(_compare_values(left, right, operator))
        if not results:
            return False
        return all(results) if str(config.get("logicalOperator", "AND")).upper() == "AND" else any(results)

    expression = config.get("condition") or config.get("expression")
    rendered = _render_template(expression or "", user_input, step_outputs, variables).strip()
    return _evaluate_simple_expression(rendered)


def _compare_values(left: str, right: str, operator: str) -> bool:
    if operator == "equals":
        return left == right
    if operator == "not_equals":
        return left != right
    if operator == "contains":
        return right in left
    if operator == "is_empty":
        return not left.strip()
    if operator == "is_not_empty":
        return bool(left.strip())
    if operator in {"greater_than", "less_than"}:
        try:
            left_num = float(left)
            right_num = float(right)
        except ValueError:
            return False
        return left_num > right_num if operator == "greater_than" else left_num < right_num
    return False


def _evaluate_simple_expression(expression: str) -> bool:
    lowered = expression.lower()
    if lowered in {"true", "yes", "1"}:
        return True
    if lowered in {"false", "no", "0", ""}:
        return False

    match = re.match(r"^(.*?)\s*(==|!=|>=|<=|>|<)\s*(.*?)$", expression)
    if not match:
        return bool(expression)

    left, operator, right = [part.strip().strip("'\"") for part in match.groups()]
    if operator == "==":
        return left == right
    if operator == "!=":
        return left != right
    try:
        left_num = float(left)
        right_num = float(right)
    except ValueError:
        return False
    if operator == ">":
        return left_num > right_num
    if operator == "<":
        return left_num < right_num
    if operator == ">=":
        return left_num >= right_num
    return left_num <= right_num


async def _execute_node(
    node: dict,
    user_input: str,
    step_outputs: dict,
    workflow: dict,
    model_config,
    variables: dict[str, object],
    session: AsyncSession | None = None,
    workspace_id: str = "default",
) -> dict:
    """执行单个节点。"""
    node_type = node["type"]
    config = node.get("config", {})
    edges = workflow.get("edges", [])
    upstream = _get_upstream_output(node["id"], step_outputs, edges)

    # 流程控制
    if node_type in ("start", "webhook"):
        starter_variables = config.get("variables", [])
        if isinstance(starter_variables, list):
            for item in starter_variables:
                if isinstance(item, dict):
                    vid = start_variable_key(item)
                    if vid:
                        variables[vid] = user_input
        return {"status": "succeeded", "output": f"收到输入：{user_input}"}

    if node_type in ("end",):
        outputs_config = config.get("outputs") or []
        rendered_outputs: dict[str, str] = {}
        if isinstance(outputs_config, list):
            for item in outputs_config:
                if not isinstance(item, dict):
                    continue
                variable_name = str(item.get("variable") or item.get("name") or "").strip()
                value_template = str(item.get("value") or item.get("valueTemplate") or "").strip()
                if not variable_name or not value_template:
                    continue
                rendered_outputs[variable_name] = _render_template(value_template, user_input, step_outputs, variables)
        if rendered_outputs:
            return {
                "status": "succeeded",
                "output": json.dumps(rendered_outputs, ensure_ascii=False),
                "outputs": rendered_outputs,
            }
        output = upstream or user_input
        return {"status": "succeeded", "output": output, "outputs": {"output": output}}

    if node_type == "condition":
        matched = _evaluate_condition(config, user_input, step_outputs, variables)
        branch = "true" if matched else "false"
        return {
            "status": "succeeded",
            "output": f"{node['title']}：条件判断结果为 {branch}。",
            "selectedHandles": {branch},
        }

    if node_type in ("loop", "iteration"):
        list_expr = config.get("listVariable") or config.get("items") or upstream or user_input
        rendered = _render_template(list_expr, user_input, step_outputs, variables)
        count = 0
        try:
            parsed = json.loads(rendered)
            if isinstance(parsed, list):
                count = len(parsed)
        except Exception:
            count = 0 if not rendered.strip() else 1
        variables["loopCount"] = count
        return {
            "status": "succeeded",
            "output": f"{node['title']}：检测到 {count} 个待处理项，当前按简化模式完成循环。",
            "selectedHandles": {"done"},
        }

    if node_type == "parallel":
        return {"status": "succeeded", "output": f"{node['title']}：并行分支已汇合。"}

    if node_type == "error":
        return {"status": "succeeded", "output": f"{node['title']}：已执行降级逻辑。"}

    # AI/LLM
    if node_type == "llm":
        messages = _build_llm_messages(node, config, user_input, upstream, step_outputs, variables)
        runtime_model_config = model_config
        raw_model = config.get("model")
        raw_model_id = None
        if isinstance(raw_model, dict):
            raw_model_id = raw_model.get("id") or raw_model.get("configId") or raw_model.get("modelConfigId")
        elif isinstance(raw_model, str):
            raw_model_id = raw_model.strip()
        if raw_model_id and session:
            from app.services.model_service import ModelConfigService

            selected = await ModelConfigService(session).get_config_by_id(raw_model_id, workspace_id, "llm")
            if selected:
                runtime_model_config = selected

        model_name = runtime_model_config.model if runtime_model_config else "mock"
        if isinstance(raw_model, dict):
            raw_model_id = raw_model.get("id") or raw_model.get("configId") or raw_model.get("modelConfigId")
            if not (
                runtime_model_config and raw_model_id and getattr(runtime_model_config, "id", None) == raw_model_id
            ):
                model_name = str(raw_model.get("name") or raw_model.get("model") or model_name)
        elif raw_model and not runtime_model_config:
            model_name = str(raw_model)
        try:
            temperature = float(
                config.get(
                    "temperature", getattr(runtime_model_config, "temperature", 0.7) if runtime_model_config else 0.7
                )
            )
        except (TypeError, ValueError):
            temperature = getattr(runtime_model_config, "temperature", 0.7) if runtime_model_config else 0.7
        try:
            max_tokens = int(
                config.get("maxTokens")
                or config.get("max_tokens")
                or (getattr(runtime_model_config, "max_tokens", 4096) if runtime_model_config else 4096)
            )
        except (TypeError, ValueError):
            max_tokens = getattr(runtime_model_config, "max_tokens", 4096) if runtime_model_config else 4096
        response_format = _parse_json_like(config.get("responseFormat") or config.get("response_format"))
        structured_enabled = _truthy(config.get("structuredOutputEnabled") or config.get("structured_output_enabled"))

        if runtime_model_config and runtime_model_config.provider_id != "mock" and runtime_model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider

            provider = create_provider(
                runtime_model_config.provider_id,
                runtime_model_config.base_url,
                runtime_model_config.api_key,
                is_full_url=getattr(runtime_model_config, "is_full_url", False),
            )
            try:
                response = await provider.chat_completion(
                    model=model_name,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                structured = None
                if structured_enabled and response_format:
                    try:
                        structured = json.loads(response.text)
                    except json.JSONDecodeError:
                        structured = None
                return {
                    "status": "succeeded",
                    "output": response.text,
                    "inputs": {
                        "messages": messages,
                        "model": model_name,
                        "temperature": temperature,
                        "maxTokens": max_tokens,
                    },
                    "outputs": {
                        "output": response.text,
                        "model": model_name,
                        "tokens": (response.input_tokens or 0) + (response.output_tokens or 0),
                        "inputTokens": response.input_tokens,
                        "outputTokens": response.output_tokens,
                        "structured": structured,
                    },
                }
            except Exception as e:
                return {"status": "failed", "output": f"模型调用失败：{str(e)[:200]}"}
        prompt = "\n\n".join(message["content"] for message in messages if message.get("content"))
        mock_output = f"## {node['title']}\n基于输入生成结果：{upstream or user_input}"
        if prompt:
            mock_output += f"\n\n指令：{prompt}"
        structured = None
        if structured_enabled and response_format:
            try:
                structured = json.loads(mock_output)
            except json.JSONDecodeError:
                structured = None
        estimated_input_tokens = _estimate_tokens(prompt)
        estimated_output_tokens = _estimate_tokens(mock_output)
        return {
            "status": "succeeded",
            "output": mock_output,
            "inputs": {"messages": messages, "model": model_name, "temperature": temperature, "maxTokens": max_tokens},
            "outputs": {
                "output": mock_output,
                "model": model_name,
                "tokens": estimated_input_tokens + estimated_output_tokens,
                "inputTokens": estimated_input_tokens,
                "outputTokens": estimated_output_tokens,
                "structured": structured,
            },
        }

    if node_type == "agent":
        prompt = _render_template(config.get("prompt", ""), user_input, step_outputs, variables)
        mock_output = f"## {node['title']}\n基于输入生成结果：{upstream or user_input}"
        if prompt:
            mock_output += f"\n\n指令：{prompt}"
        return {"status": "succeeded", "output": mock_output}

    if node_type == "classifier":
        classes = config.get("classes", [])
        if classes:
            return {"status": "succeeded", "output": f"分类结果：{classes[0].get('name', '未知')}"}
        return {"status": "succeeded", "output": "分类完成"}

    # 数据处理
    if node_type == "template":
        tpl = config.get("template", upstream or user_input)
        result = _render_template(tpl, user_input, step_outputs, variables)
        return {"status": "succeeded", "output": result or "模板处理完成"}

    if node_type == "code":
        language = config.get("language", "javascript")
        return {"status": "succeeded", "output": f"{node['title']}：{language} 代码执行完成。"}

    if node_type == "variable":
        variable_name = config.get("variableName") or config.get("name") or "value"
        value = _render_template(config.get("value", upstream or user_input), user_input, step_outputs, variables)
        variables[str(variable_name)] = value
        return {"status": "succeeded", "output": f"{node['title']}：变量 {variable_name} 已更新为 {value}"}

    if node_type == "var-agg":
        return {"status": "succeeded", "output": f"{node['title']}：已聚合 {len(step_outputs)} 个分支输出。"}

    if node_type == "param-extract":
        return {"status": "succeeded", "output": f"{node['title']}：参数提取完成。"}

    if node_type == "datetime":
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        fmt = config.get("format") or "%Y-%m-%d %H:%M:%S"
        if fmt == "custom":
            fmt = config.get("customFormat") or "%Y-%m-%d %H:%M:%S"
        timezone_name = config.get("timezone") or "Asia/Shanghai"
        timezone_aliases = {
            "utc": "UTC",
            "beijing": "Asia/Shanghai",
            "tokyo": "Asia/Tokyo",
            "newyork": "America/New_York",
            "london": "Europe/London",
        }
        resolved_timezone_name = timezone_aliases.get(str(timezone_name), str(timezone_name))
        try:
            tz = UTC if resolved_timezone_name == "UTC" else ZoneInfo(resolved_timezone_name)
        except ZoneInfoNotFoundError:
            return {
                "status": "failed",
                "output": f"Invalid timezone: {timezone_name}",
                "error": f"Invalid timezone: {timezone_name}",
            }
        now = datetime.now(tz)
        value = now.strftime(fmt)
        variables["datetime"] = value
        variables["timestamp"] = int(now.timestamp())
        return {"status": "succeeded", "output": value}

    if node_type == "calculator":
        expression = _render_template(config.get("expression", ""), user_input, step_outputs, variables)
        return {"status": "succeeded", "output": f"{node['title']}：计算完成。表达式：{expression or '未提供'}"}

    # 集成
    if node_type in ("api", "http"):
        method = config.get("method", "GET")
        url = _render_template(config.get("url", ""), user_input, step_outputs, variables)
        return {"status": "succeeded", "output": f"{node['title']}：{method} {url or '未配置 URL'} 请求完成（模拟）。"}

    if node_type == "tool":
        return {"status": "succeeded", "output": f"{node['title']}：工具调用完成。"}

    # 通信
    if node_type in ("slack", "gmail", "wecom", "discord", "email"):
        recipient = _render_template(config.get("recipient", ""), user_input, step_outputs, variables)
        return {
            "status": "succeeded",
            "output": f"{node['title']}：消息已准备发送到 {recipient or '默认目标'}（模拟）。",
        }

    return {"status": "succeeded", "output": f"{node['title']}：节点执行完成。"}


# ── 持久队列入队（V30-WP-03-2，v3.0）──────────────────────────


async def enqueue_workflow_run(
    workflow_id: str,
    input_text: str,
    *,
    workspace_id: str,
    actor_user_id: str | None = None,
    invocation_source: str = "platform",
    target_node_id: str | None = None,
    input_variables: dict[str, object] | None = None,
    workflow_snapshot: dict | None = None,
    pinned_step_outputs: dict[str, str] | None = None,
    run_id: str | None = None,
    model: str = "",
    transaction: AsyncSession | None = None,
    published_revision_id: str | None = None,
) -> dict:
    """queued 模式入口（03-2）：写 run（queued）+ 入队后返回，不执行。

    * run 行先落（GET /workflows/runs/{id} 可轮询），worker 认领后调用既有
      执行器（尾部持久化已是 update-or-create——入队建行被复用，无重复）；
    * 幂等：同 run_id 重复入队返回既有行；
    * 执行输入随队列 payload 携带（input_variables/node_id/resume 等调度
      参数），workflow 定义 worker 侧按 workflow_id 从库读；
    * 返回形态与既有 run 响应同构（id/status 字段在），status="queued"。
    """
    from app.repositories.workflow_run_repository import WorkflowRunRepository

    # Schedule admission must commit its clock advance and both rows together.
    # A borrowed transaction is never committed or closed by this helper.
    run_id = str(run_id or f"wfr_{uuid.uuid4().hex}")
    async with (nullcontext(transaction) if transaction is not None else session_factory.create_session()) as session:
        if published_revision_id is not None:
            # Bound by the server-side publication adapter, never the editable draft or request JSON.
            if not published_revision_id or not workflow_snapshot or workflow_snapshot.get("id") != workflow_id:
                raise ValueError("Invalid published workflow snapshot")
            workflow = workflow_snapshot
        else:
            workflow = await get_workflow_db(session, workflow_id, tenant_id=workspace_id)
        if not workflow and invocation_source in {"schedule", "workflow_tool"}:
            raise ValueError("Workflow not found in this workspace")
        payload = {
            "id": run_id,
            "workflowId": workflow_id,
            "workflowName": (workflow or {}).get("name", ""),
            "workflowHash": workflow_definition_hash(workflow) if workflow else None,
            "targetNodeId": target_node_id or "",
            "invocationSource": invocation_source,
            "input": input_text,
            "output": "",
            "status": "queued",
            "steps": [],
            "currentStep": 0,
            "progress": 0,
            "model": model,
            "tokens": 0,
            "durationMs": 0,
            "actorUserId": actor_user_id,
            "traceSpans": [],
            "traceSummary": {"spanCount": 0, "hasErrors": False},
            "checkpoint": {},
        }
        repository = WorkflowRunRepository(session)
        existing = await repository.get(run_id, tenant_id=workspace_id)
        if existing is None:
            await repository.create_with_steps(payload, tenant_id=workspace_id)
        queue_repo = WorkflowRunQueueRepository(session)
        await queue_repo.enqueue(
            run_id=run_id,
            workspace_id=workspace_id,
            workflow_id=workflow_id,
            payload={
                "inputText": input_text[:5000],
                "inputVariables": input_variables or {},
                "targetNodeId": target_node_id or "",
                "pinnedStepOutputs": pinned_step_outputs or {},
                "workflowSnapshot": workflow_snapshot or {},
                **({"publishedRevisionId": published_revision_id} if published_revision_id else {}),
                "invocationSource": invocation_source,
                "actorUserId": actor_user_id,
                "model": model,
                "workflowId": workflow_id,
            },
        )
        if transaction is None:
            await session.commit()
            logger.info("Workflow run enqueued: id=%s workflow=%s source=%s", run_id, workflow_id, invocation_source)
    return payload


# ── 队列 lifecycle 请求（V30-WP-03-4 跨实例取消/暂停/恢复，API 侧）──────────

#: 可发起取消/暂停的来源状态；paused 只可恢复，终态不可再操作
_LIFECYCLE_REQUEST_STATUSES = (QUEUE_STATUS_QUEUED, QUEUE_STATUS_LEASED)


async def _sync_run_row_status(session: AsyncSession, run_id: str, workspace_id: str, status: str) -> None:
    """run 行状态随队列 lifecycle 同步（只改 status，不动步骤/输出；终态行不回写）。"""
    repository = WorkflowRunRepository(session)
    existing = await repository.get(run_id, tenant_id=workspace_id)
    if existing is None or existing.status in _RUN_TERMINAL_STATUSES:
        return
    existing.status = status
    await session.flush()


async def request_workflow_run_cancel(
    *, session: AsyncSession, run_id: str, workspace_id: str
) -> WorkflowRunQueue:
    """跨实例取消（03-4）：queued 行直接终态；leased 行置标志，worker 检查点消费。

    合法性两段判定：先按快照读排除明显非法状态（已暂停/终态），再按 repo 行锁读
    之后的结果确认受理——与认领/暂停收口互斥，无「检查后状态被改」的间隙。
    记录不存在/不属于本工作区 → ``QueueRecordMissingError``（404 口径）；
    其余状态 → ``QueueStatusError``（409）。
    """
    repo = WorkflowRunQueueRepository(session)
    current = await repo.get(run_id, workspace_id=workspace_id)
    if current is None:
        raise QueueRecordMissingError(f"队列记录不存在：{run_id}")
    if current.status not in _LIFECYCLE_REQUEST_STATUSES:
        raise QueueStatusError(f"当前状态不可取消：{current.status}")
    row = await repo.request_cancel(run_id, workspace_id=workspace_id)
    if row is not None and row.status == QUEUE_STATUS_CANCELLED:
        # 未认领即取消：run 行同步终态（GET 即见 cancelled）
        await _sync_run_row_status(session, run_id, workspace_id, "cancelled")
        return row
    if row is None or row.status != QUEUE_STATUS_LEASED or not row.cancel_requested:
        raise QueueStatusError(f"当前状态不可取消：{row.status if row else 'missing'}")
    return row


async def request_workflow_run_pause(
    *, session: AsyncSession, run_id: str, workspace_id: str
) -> WorkflowRunQueue:
    """跨实例暂停（03-4）：queued 行立即 paused；leased 行置标志，worker 在安全点收口。

    合法性两段判定（同取消）。记录不存在 → ``QueueRecordMissingError``（404）；
    其余状态（含已暂停、终态）→ ``QueueStatusError``（409）。
    """
    repo = WorkflowRunQueueRepository(session)
    current = await repo.get(run_id, workspace_id=workspace_id)
    if current is None:
        raise QueueRecordMissingError(f"队列记录不存在：{run_id}")
    if current.status not in _LIFECYCLE_REQUEST_STATUSES:
        raise QueueStatusError(f"当前状态不可暂停：{current.status}")
    row = await repo.request_pause(run_id, workspace_id=workspace_id)
    if row is not None and row.status == QUEUE_STATUS_PAUSED:
        # 未认领即暂停：run 行同步 paused（GET 即见 paused）
        await _sync_run_row_status(session, run_id, workspace_id, "paused")
        return row
    if row is None or row.status != QUEUE_STATUS_LEASED or not row.pause_requested:
        raise QueueStatusError(f"当前状态不可暂停：{row.status if row else 'missing'}")
    return row


async def request_workflow_run_resume(
    *, session: AsyncSession, run_id: str, workspace_id: str
) -> WorkflowRunQueue:
    """跨实例恢复（03-4）：仅 paused 可恢复——回 queued，任一 worker 认领后经
    ``payload["resume"]`` 续跑（已完成步骤不重跑）。

    记录不存在 → ``QueueRecordMissingError``（404）；非 paused →
    ``QueueStatusError``（409，repo 在行锁下判定）。
    """
    repo = WorkflowRunQueueRepository(session)
    if await repo.get(run_id, workspace_id=workspace_id) is None:
        raise QueueRecordMissingError(f"队列记录不存在：{run_id}")
    row = await repo.resume(run_id, workspace_id=workspace_id)
    if row is not None:
        await _sync_run_row_status(session, run_id, workspace_id, "queued")
    return row


# ── 队列 durable approval（V30-WP-03-5 审批等待落库释放，v3.0）─────────────────
#
# 引擎 ↔ worker 协议（审批等待不占 worker，全部状态在 DB）：
#
# 1. 引擎到达审批节点不在协程里阻塞：``_pause_workflow_for_approval`` 先落库（run 行
#    waiting_approval + checkpoint/approval_*），执行器返回值 ``status == "waiting_approval"``
#    即结构化挂起信号（``WaitingApprovalSignal``）；checkpoint 不随返回值走，单一事实源 =
#    ``workflow_runs.checkpoint``；
# 2. worker 收到信号后 fenced 释放（``release_workflow_run_for_approval``）：队列行
#    leased → queued + wake_at（= run 行 approval_expires_at），租约释放，checkpoint 入
#    ``payload["resume"]``；
# 3. 批准（``resume_workflow_run``）：清 wake_at + ``payload["approvedApprovalId"]``，立即可
#    认领；拒绝：队列行 cancelled；
# 4. worker 认领后以 ``resume_checkpoint=payload["resume"]``、
#    ``approved_approval_id=payload["approvedApprovalId"]`` 调 ``run_workflow``——引擎既有
#    ``approval_granted`` 判定命中，从审批节点续跑至终态；
# 5. 到期未批准：队列行 expired + run 行 expired（worker tick 到期扫描 + 认领兜底）。


class WorkflowApprovalExpiredError(ValueError):
    """审批已过期（运行 expired，终态）：批准端点拒绝续跑并留审计（03-5 AC4）。"""


@dataclass(frozen=True)
class WaitingApprovalSignal:
    """引擎 → worker 的结构化审批挂起信号（执行器返回值 ``status == "waiting_approval"``）。

    信号只在进程内即时消费（worker 收到即落库释放），跨重启的续跑依据是 DB：run 行的
    checkpoint/approval_* 与队列行的 ``payload["resume"]``/wake_at。"""

    approval_id: str
    expires_at: datetime | None


def waiting_approval_signal(result: object) -> WaitingApprovalSignal | None:
    """把执行器返回值解析为审批挂起信号；非挂起结果（终态等）返回 None。"""
    if not isinstance(result, dict) or result.get("status") != WAITING_APPROVAL_STATUS:
        return None
    expires_at = result.get("approvalExpiresAt")
    if isinstance(expires_at, str):
        try:
            expires_at = datetime.fromisoformat(expires_at)
        except ValueError:
            expires_at = None
    return WaitingApprovalSignal(
        approval_id=str(result.get("approvalId") or ""),
        expires_at=expires_at if isinstance(expires_at, datetime) else None,
    )


def is_approval_wait_row(row: WorkflowRunQueue | None) -> bool:
    """队列行是否为「审批等待行」（03-5）：queued 且带唤醒点（durable wait 尚未被唤醒）。"""
    return row is not None and row.status == QUEUE_STATUS_QUEUED and row.wake_at is not None


async def release_workflow_run_for_approval(
    session: AsyncSession,
    *,
    run_id: str,
    workspace_id: str,
    lease_owner: str,
    fencing_token: int,
) -> dict | None:
    """审批等待释放（03-5，调用方事务，fenced）：队列行 leased → queued + wake_at（租约
    释放，活动租约数 0），引擎已落库的审批 checkpoint 入 ``payload["resume"]``；run 行
    运行态保持 waiting_approval（被暂停-恢复等 lifecycle 改写时复位）。

    * checkpoint 与截止时间都取自 run 行（引擎 ``_pause_workflow_for_approval`` 的落库
      结果）——队列 wake_at 与审批端点的过期判定（approval_expires_at）同源；
    * 调用方（worker 收口）已按「队列行 → run 行」锁序持有两行锁，本函数内的行锁读是
      同事务重入；
    * run 行已无未决审批（快照失配/已被处理）返回 None：调用方按「本轮认领已收口」处理。
    """
    run = await WorkflowRunRepository(session).get_for_update(run_id, tenant_id=workspace_id)
    if run is None or run.approval_status != "pending" or not run.approval_id:
        return None
    checkpoint = dict(run.checkpoint or {})
    if checkpoint.get("approvalId") != run.approval_id:
        return None
    wake_at = run.approval_expires_at or datetime.now(timezone.utc) + timedelta(
        minutes=DEFAULT_APPROVAL_TIMEOUT_MINUTES
    )
    await WorkflowRunQueueRepository(session).set_wake_at(
        run_id,
        workspace_id=workspace_id,
        lease_owner=lease_owner,
        fencing_token=fencing_token,
        wake_at=wake_at,
        resume_hint=checkpoint,
    )
    if run.status != WAITING_APPROVAL_STATUS:
        run.status = WAITING_APPROVAL_STATUS
    await session.flush()
    return checkpoint


async def parked_approval_outcome(
    session: AsyncSession,
    *,
    run_id: str,
    workspace_id: str,
    payload: dict,
    now: datetime | None = None,
) -> str | None:
    """被认领的行是否仍停在审批等待上（03-5，认领兜底）——审批状态以 run 行为准。

    返回 ``"approval_expired"``（截止已到：到期行在扫描之前被认领，由本次认领收口过期，
    不重入引擎）、``"waiting_approval"``（重建释放：释放窗口内 worker 崩溃后的租约回收、
    等待中被暂停后恢复——审批前已完成步骤不重跑）、None（无未决审批或已批准：放行续跑）。

    行锁读 run 行（调用方须先持队列行锁——全仓锁序「队列行 → run 行」）：随后的释放/过期
    收口在同一事务内按同一快照落库，不被并发批准交错。"""
    run = await WorkflowRunRepository(session).get_for_update(run_id, tenant_id=workspace_id)
    if run is None or run.approval_status != "pending" or not run.approval_id:
        return None
    if payload.get(APPROVED_APPROVAL_ID_KEY) == run.approval_id:
        return None
    deadline = run.approval_expires_at
    if deadline is None or deadline <= (now or datetime.now(timezone.utc)):
        return "approval_expired"
    return WAITING_APPROVAL_STATUS


async def expire_workflow_run_approval(
    session: AsyncSession,
    *,
    run_id: str,
    workspace_id: str,
    fencing_token: int,
    reason: str = "approval timed out",
    channel: str = "worker",
    now: datetime | None = None,
) -> bool:
    """审批到期过期（03-5，调用方事务，fenced）：队列行 → expired + run 行 expired
    （approval_status expired，终态）+ 审计 ``workflow.run_approval_expired``。

    tick 到期扫描、认领兜底与审批端点的惰性过期共用。锁序 队列行 → run 行：队列行须是
    到期的等待行（queued + wake_at 已到）或调用方持租约的 leased 行（认领兜底），run 行
    须仍在等该审批且截止已到；否则返回 False（候选留给认领/批准，不改任何状态）。"""
    now = now or datetime.now(timezone.utc)
    queue_repo = WorkflowRunQueueRepository(session)
    queue_row = await queue_repo.get(run_id, workspace_id=workspace_id, for_update=True)
    if queue_row is None or queue_row.status not in (QUEUE_STATUS_QUEUED, QUEUE_STATUS_LEASED):
        return False
    if queue_row.status == QUEUE_STATUS_QUEUED and (queue_row.wake_at is None or queue_row.wake_at > now):
        return False
    run = await WorkflowRunRepository(session).get_for_update(run_id, tenant_id=workspace_id)
    if run is None or run.status in _RUN_TERMINAL_STATUSES:
        return False
    if run.approval_status != "pending" or not run.approval_id:
        return False
    if run.approval_expires_at is not None and run.approval_expires_at > now:
        return False
    await queue_repo.mark_expired(
        run_id, workspace_id=workspace_id, fencing_token=fencing_token, reason=reason, now=now
    )
    run.status = "expired"
    run.approval_status = "expired"
    run.output = WORKFLOW_APPROVAL_EXPIRED_OUTPUT
    await session.flush()
    from app.services import identity_service

    await identity_service.append_audit_log(
        session,
        workspace_id=run.tenant_id,
        actor_id=None,
        action="workflow.run_approval_expired",
        resource_type="workflow_run",
        resource_id=run.id,
        metadata={
            "approvalId": run.approval_id,
            "workflowId": run.workflow_id,
            "reason": reason,
            "channel": channel,
        },
    )
    logger.info(
        "Workflow run approval expired: run=%s approval=%s channel=%s",
        run.id,
        run.approval_id,
        channel,
    )
    return True
