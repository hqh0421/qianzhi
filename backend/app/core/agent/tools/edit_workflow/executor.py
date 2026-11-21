"""LLM 防御层 + 工具执行器（千智自增，Sim 无对应）。"""

from __future__ import annotations

import copy
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tools.registry import AgentToolExecutionResult
from app.core.workflow.guardrails import validate_workflow_for_persistence
from app.libs.logging import get_logger

from .builders import _normalize_block_ids, _update_refs_in_dict
from .engine import _apply_operations
from .helpers import _load_workflow, _persist_workflow
from .schemas import (
    EditWorkflowOperation,
    _is_deferred_skipped,
)

logger = get_logger("agent.tools.edit_workflow.executor")


# ── Lenient JSON Parser ────────────────────────────────────────


def _lenient_json_loads(text: str) -> Any:
    """容错 JSON 解析，处理 mimo 等弱模型输出的格式瑕疵。

    策略：
    1. 直接 json.loads
    2. 去掉尾部逗号重试
    3. 逐字符补全未闭合的括号/引号重试
    """
    import json as _json
    import re

    # 1. 直接解析
    try:
        result = _json.loads(text)
        logger.debug("_lenient_json_loads: direct parse OK")
        return result
    except (ValueError, TypeError) as e:
        logger.debug("_lenient_json_loads: direct parse failed: %s", e)

    # 2. 去掉尾部逗号（数组/对象最后一个元素后的逗号）
    fixed = re.sub(r',\s*([}\]])', r'\1', text)
    try:
        result = _json.loads(fixed)
        logger.debug("_lenient_json_loads: trailing-comma fix OK")
        return result
    except (ValueError, TypeError):
        pass

    def _close_fragment(fragment: str) -> Any:
        stack = []
        in_string = False
        escape_next = False
        for ch in fragment:
            if escape_next:
                escape_next = False
                continue
            if ch == '\\' and in_string:
                escape_next = True
                continue
            if ch == '"' and not escape_next:
                in_string = not in_string
                continue
            if not in_string:
                if ch in ('{', '['):
                    stack.append(ch)
                elif ch == '}' and stack and stack[-1] == '{':
                    stack.pop()
                elif ch == ']' and stack and stack[-1] == '[':
                    stack.pop()

        suffix = ''
        if in_string:
            suffix += '"'
        for bracket in reversed(stack):
            suffix += '}' if bracket == '{' else ']'
        attempt = fragment + suffix
        return _json.loads(attempt), suffix

    # 3. 逐字符补全未闭合的括号和引号
    stack = []
    in_string = False
    escape_next = False
    for ch in text:
        if escape_next:
            escape_next = False
            continue
        if ch == '\\' and in_string:
            escape_next = True
            continue
        if ch == '"' and not escape_next:
            in_string = not in_string
            continue
        if not in_string:
            if ch in ('{', '['):
                stack.append(ch)
            elif ch == '}' and stack and stack[-1] == '{':
                stack.pop()
            elif ch == ']' and stack and stack[-1] == '[':
                stack.pop()

    suffix = ('"' if in_string else '') + ''.join('}' if bracket == '{' else ']' for bracket in reversed(stack))
    if suffix:
        try:
            result, added_suffix = _close_fragment(text)
            logger.warning("_lenient_json_loads: bracket-fix OK, added suffix=%r", added_suffix)
            return result
        except (ValueError, TypeError):
            pass

    # 4. 针对尾部损坏/截断：回退到报错位置前最后一个安全分隔符，再补全括号
    try:
        _json.loads(text)
    except _json.JSONDecodeError as exc:
        if exc.pos and exc.pos < len(text):
            prefix = text[:exc.pos]
            candidates: list[str] = []
            for sep in [',', '{', '[']:
                idx = prefix.rfind(sep)
                if idx > 0:
                    candidate = prefix[:idx]
                    candidate = candidate.rstrip(', \r\n\t')
                    if candidate:
                        candidates.append(candidate)
            for candidate in candidates:
                try:
                    result, added_suffix = _close_fragment(candidate)
                    logger.warning(
                        "_lenient_json_loads: truncation-recovery OK, errorPos=%d trimmedChars=%d added suffix=%r",
                        exc.pos,
                        len(text) - len(candidate),
                        added_suffix,
                    )
                    return result
                except (ValueError, TypeError):
                    continue

    logger.warning("_lenient_json_loads: all attempts failed, input=%s", repr(text)[:300])
    return text  # 返回原始字符串，让上层处理


# ── Coerce Operations ──────────────────────────────────────────


def _coerce_operations(raw: Any) -> list[dict[str, Any]]:
    """兼容解析 LLM 发送的非标 operations 格式。

    使用统一别名表，一次性覆盖主流 LLM 的字段名变体（camelCase、
    缩写、同义词等），无需逐模型适配。

    已覆盖模型族：OpenAI / Qwen / DeepSeek / Gemini / Claude / mimo 等
    """
    logger.debug("_coerce_operations input: type=%s, repr=%s", type(raw).__name__, repr(raw)[:500])
    if isinstance(raw, str):
        raw = _lenient_json_loads(raw)

    if isinstance(raw, dict):
        if "operations" in raw:
            raw = raw["operations"]
        elif "ops" in raw:
            raw = raw["ops"]
        else:
            raw = [raw]

    if not isinstance(raw, list):
        return []

    # ── 统一别名表 ──
    _OP_ALIASES: dict[str, list[str]] = {
        "operation_type": ["op", "operationType", "operation_type"],
        "block_id":       ["id", "nodeId", "blockId", "block_id"],
    }
    _PARAM_ALIASES: dict[str, list[str]] = {
        "type":        ["type", "nodeType"],
        "name":        ["name", "title"],
        "config":      ["config", "inputs"],
        "description": ["description"],
        "connections": ["connections"],
    }
    # 规范操作类型值的映射（LLM 可能传各种缩写）
    _OP_TYPE_VALUES: dict[str, str] = {
        "create": "add",
        "insert": "add",
        "update": "edit",
        "modify": "edit",
        "remove": "delete",
    }

    def _pick(d: dict, canonical: str, aliases: list[str]) -> None:
        """从 d 中找到 canonical 或任一 alias 的值，写入 canonical 并删除所有别名。"""
        if canonical in d:
            return
        for alias in aliases:
            if alias in d:
                d[canonical] = d.pop(alias)
                # 删除其余别名（避免残留）
                for other in aliases:
                    if other not in (alias, canonical) and other in d:
                        d.pop(other)
                return

    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        op = dict(item)  # shallow copy

        # ── 顶层字段标准化 ──
        _pick(op, "operation_type", _OP_ALIASES["operation_type"])
        _pick(op, "block_id", _OP_ALIASES["block_id"])

        # 规范化操作类型值（add/edit/delete/subflow）；连线仅通过 params.connections
        if "operation_type" in op:
            op["operation_type"] = _OP_TYPE_VALUES.get(op["operation_type"], op["operation_type"])

        # ── 扁平字段 → params ──
        params = op.pop("params", None) or {}

        # config / inputs 作为顶层字段时，提取到 params["config"]
        for alias in ["config", "inputs"]:
            if alias in op:
                if "config" not in params:
                    params["config"] = op.pop(alias)
                else:
                    op.pop(alias, None)

        # 其他 params 别名
        for canonical, aliases in _PARAM_ALIASES.items():
            if canonical == "config":
                continue  # 已处理
            if canonical in params:
                for alias in aliases:
                    op.pop(alias, None)
                continue
            for alias in aliases:
                if alias in op:
                    params[canonical] = op.pop(alias)
                    # 删除其余别名
                    for other in aliases:
                        if other != alias and other in op:
                            op.pop(other)
                    break

        if params:
            op["params"] = params

        # ── 清理无关字段，只保留规范字段 ──
        for key in list(op.keys()):
            if key not in ("operation_type", "block_id", "params"):
                op.pop(key, None)

        result.append(op)

    return result


# ── Tool Executor ──────────────────────────────────────────────


async def _edit_workflow_executor(
    payload: dict[str, Any],
    session: AsyncSession | None,
) -> AgentToolExecutionResult:
    workflow_id = payload["workflow_id"]
    workspace_id = payload.get("workspace_id")
    operations_raw = payload.get("operations") or []
    dry_run = payload.get("dry_run", False)

    if not operations_raw:
        # 空 operations 视为 no-op，返回当前状态（避免因 LLM token 耗尽导致崩溃）
        workflow = await _load_workflow(session, workflow_id, workspace_id)
        nodes = workflow.get("nodes", [])
        edges = workflow.get("edges", [])
        return AgentToolExecutionResult(
            ok=True,
            summary=f"未执行任何操作（operations 为空），工作流保持 {len(nodes)} 个节点、{len(edges)} 条连线不变",
            data={"workflowId": workflow_id, "operations": 0, "nodeCount": len(nodes), "edgeCount": len(edges)},
        )

    current_workflow = payload.get("current_workflow")
    if current_workflow is not None:
        if not isinstance(current_workflow, dict):
            raise ValueError("内部预览工作流格式无效")
        current_workflow_id = current_workflow.get("id")
        if current_workflow_id and current_workflow_id != workflow_id:
            raise ValueError("内部预览工作流与目标 workflowId 不匹配")
        workflow = copy.deepcopy(current_workflow)
        logger.info(
            "Using request-scoped workflow preview: workflow=%s nodes=%d edges=%d",
            workflow_id,
            len(workflow.get("nodes", [])),
            len(workflow.get("edges", [])),
        )
    else:
        workflow = await _load_workflow(session, workflow_id, workspace_id)
        # 模块 02 FR-2：agent 编辑前建 checkpoint（与 copilot 链路同语义），
        # 会话回退的产物撤销依赖它回滚到改前状态。dry_run 不落库不建点。
        if not dry_run and session is not None:
            from app.services.workflow_checkpoint_service import WorkflowCheckpointService

            conversation_id = payload.get("conversation_id") or payload.get("conversationId")
            checkpoint_service = WorkflowCheckpointService(session)
            checkpoint = await checkpoint_service.create_checkpoint(
                workflow_id=workflow_id,
                conversation_id=str(conversation_id) if conversation_id else None,
                label="Before agent edit",
                tenant_id=workspace_id,
            )
            if checkpoint:
                logger.info("Pre-edit checkpoint created by agent edit: %s", checkpoint.get("id"))

    # model_validator 已完成 coerce，这里直接校验每个 operation
    operations = [EditWorkflowOperation.model_validate(op) for op in operations_raw]

    # Carry aliases resolved by earlier calls in this request. This is trusted
    # runtime context and is never accepted from the model-facing tool schema.
    known_id_mapping = payload.get("block_id_mapping") or {}
    if not isinstance(known_id_mapping, dict):
        raise ValueError("内部节点 ID 映射格式无效")
    known_id_mapping = {
        str(alias): str(node_id)
        for alias, node_id in known_id_mapping.items()
        if alias and node_id
    }
    if known_id_mapping:
        for operation in operations:
            if operation.block_id in known_id_mapping:
                operation.block_id = known_id_mapping[operation.block_id]
            if operation.params:
                _update_refs_in_dict(operation.params, known_id_mapping)

    # 规范化 block ID（对齐 Sim normalizeBlockIdsInOperations）
    operations, new_id_mapping = _normalize_block_ids(
        operations,
        workflow_id,
        {str(node.get("id")) for node in workflow.get("nodes", []) if node.get("id")},
    )
    id_mapping = {**known_id_mapping, **new_id_mapping}
    if id_mapping:
        logger.info("Normalized block IDs: %s", id_mapping)

    result = _apply_operations(workflow, operations)

    wf = result["workflow"]
    lint = result["lint"]
    skipped = result["skipped"]
    validation_errors = result["validationErrors"]

    # 构建 lint 消息（对齐 Sim formatWorkflowLintMessage）
    lint_message = None
    if lint["hasIssues"]:
        parts = []
        if lint["orphanBlocks"]:
            names = ", ".join(f'"{b["blockName"] or b["blockId"]}"' for b in lint["orphanBlocks"])
            parts.append(f"无入边的节点：{names}")
        if lint["deadEndBlocks"]:
            names = ", ".join(f'"{b["blockName"] or b["blockId"]}"' for b in lint["deadEndBlocks"])
            parts.append(f"无出边的节点：{names}")
        if lint["danglingEdges"]:
            refs = ", ".join(f'{e["source"]}→{e["target"]}' for e in lint["danglingEdges"])
            parts.append(f"悬挂边：{refs}")
        if lint.get("invalidReferences"):
            refs = ", ".join(f'{r["reference"]}（节点 {r["missingId"]} 不存在）' for r in lint["invalidReferences"])
            parts.append(f"无效的输出引用：{refs}。请使用实际的节点 ID，例如 {{{{nodeId.output}}}}")
        if lint.get("redundantEdges"):
            refs = ", ".join(f'{e["source"]}→{e["target"]}' for e in lint["redundantEdges"])
            parts.append(f"存在绕过/冗余连线：{refs}。请删除直连边，只保留明确的主路径或汇聚路径")
        lint_message = f"工作流存在问题，请修复：{'; '.join(parts)}"

    # 分离 genuinely skipped vs deferred（对齐 Sim）
    genuine_skipped = [s for s in skipped if not _is_deferred_skipped(s)]
    deferred_items = [s for s in skipped if _is_deferred_skipped(s)]

    # 分离 DAG 校验错误和输入校验错误
    dag_errors = [e for e in validation_errors if not e.get("blockId")]
    input_error_items = [e for e in validation_errors if e.get("blockId")]

    # 构建输入校验错误消息
    input_errors = None
    input_message = None
    if input_error_items:
        input_errors = [f'Block "{e["blockId"]}": {e["error"]}' for e in input_error_items]
        input_message = f"{len(input_errors)} 个输入因校验错误被拒绝。工作流已用有效输入更新。错误：{'; '.join(input_errors)}"

    # 构建 DAG 校验错误消息
    dag_errors_list = None
    dag_message = None
    if dag_errors:
        dag_errors_list = [e["error"] for e in dag_errors]
        dag_message = "工作流连接存在问题：" + "; ".join(dag_errors_list) + "。请在下一步修复节点连线。"

    # 构建 skipped 消息
    skipped_message = None
    if genuine_skipped:
        skipped_message = f"{len(genuine_skipped)} 个操作被跳过（未应用）。详情：{'; '.join(s['reason'] for s in genuine_skipped)}"

    # 构建 deferred 消息（对齐 Sim deferredMessage）
    deferred_message = None
    if deferred_items:
        deferred_message = (
            f"{len(deferred_items)} 条边因目标节点尚不存在而被延迟。"
            "这不是错误，不需要修复：引擎会在目标节点存在后自动连线。"
            f"详情：{'; '.join(d['reason'] for d in deferred_items)}"
        )

    # 构建操作冲突消息
    operation_conflicts = result.get("operationConflicts", [])
    conflicts_message = None
    if operation_conflicts:
        conflicts_parts = [c.get("reason", "") for c in operation_conflicts]
        conflicts_message = f"检测到 {len(operation_conflicts)} 个操作冲突：{'; '.join(conflicts_parts)}"

    # dry-run 允许跨多个 edit_workflow 调用逐步构建图，最终快照由子智能体
    # _auto_validate_workflow 统一执行硬校验。正式写入仍保持持久化门禁。
    if not dry_run:
        validate_workflow_for_persistence(wf, reject_lint=False)

    # 对齐 Sim：edit_workflow 应用可用操作并持久化中间状态。
    # lint/DAG/skipped/conflicts 都作为诊断返回给模型继续修复，不把工具调用本身标记为失败。
    if not dry_run:
        await _persist_workflow(session, wf, workspace_id)
    else:
        logger.info("dryRun mode: skipping persist for workflow=%s", workflow_id)

    logger.info(
        "edit_workflow completed: workflow=%s nodes=%d edges=%d operations=%d lint=%s skipped=%d dryRun=%s",
        workflow_id,
        len(wf.get("nodes", [])),
        len(wf.get("edges", [])),
        len(operations),
        lint["hasIssues"],
        len(genuine_skipped),
        dry_run,
    )

    result_data: dict[str, Any] = {
        "workflowId": workflow_id,
        "operations": len(operations),
        "nodeCount": len(wf.get("nodes", [])),
        "edgeCount": len(wf.get("edges", [])),
        "lint": lint,
        "dryRun": dry_run,
    }
    if id_mapping:
        result_data["idMapping"] = id_mapping
    if dry_run:
        result_data["workflowPreview"] = wf
    if operation_conflicts:
        result_data["operationConflicts"] = operation_conflicts
        result_data["operationConflictsMessage"] = conflicts_message
    if lint_message:
        result_data["lintMessage"] = lint_message
    if input_errors:
        result_data["inputValidationErrors"] = input_errors
        result_data["inputValidationMessage"] = input_message
    if dag_errors_list:
        result_data["dagValidationErrors"] = dag_errors_list
        result_data["dagValidationMessage"] = dag_message
    if genuine_skipped:
        result_data["skippedItems"] = genuine_skipped
        result_data["skippedItemsMessage"] = skipped_message
    if deferred_items:
        result_data["deferredConnections"] = deferred_items
        result_data["deferredMessage"] = deferred_message

    if dry_run:
        summary_text = f"[预览] 将执行 {len(operations)} 个操作，工作流将包含 {len(wf.get('nodes', []))} 个节点、{len(wf.get('edges', []))} 条连线（未实际执行）"
    else:
        summary_text = f"已执行 {len(operations)} 个操作，工作流包含 {len(wf.get('nodes', []))} 个节点、{len(wf.get('edges', []))} 条连线"
    if conflicts_message:
        summary_text += f"。⚠ {conflicts_message}"
    if dag_message:
        summary_text += f"。⚠ {dag_message}"
    if skipped_message:
        summary_text += f"。⚠ {skipped_message}"

    return AgentToolExecutionResult(
        ok=True,
        summary=summary_text,
        data=result_data,
        errors=[msg for msg in (lint_message, dag_message, conflicts_message, skipped_message) if msg],
        workflow_diff=result["diff"],
    )
