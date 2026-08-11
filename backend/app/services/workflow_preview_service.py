"""Workflow edit preview lifecycle.

This is intentionally in-memory for the first production path. The API shape is
kept service-backed so it can move to a database table without changing callers.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workflow.guardrails import WorkflowGateError, validate_workflow_for_persistence
from app.libs.logging import get_logger, safe_log_preview
from app.models.conversation import Conversation, ConversationMessage
from app.services import workflow_service

logger = get_logger("service.workflow_preview")

PREVIEW_TTL_SECONDS = 30 * 60


class WorkflowPreviewError(ValueError):
    pass


@dataclass
class WorkflowPreview:
    id: str
    workflow_id: str
    workspace_id: str
    conversation_id: str | None
    workflow: dict[str, Any]
    workflow_diff: dict[str, Any]
    tool_calls: list[dict[str, Any]]
    base_hash: str
    created_at: float
    expires_at: float
    status: str = "pending"


_preview_lock = asyncio.Lock()
_previews: dict[str, WorkflowPreview] = {}


def workflow_state_hash(workflow: dict[str, Any] | None) -> str:
    if not workflow:
        return ""
    canonical = {
        "id": workflow.get("id"),
        "name": workflow.get("name"),
        "description": workflow.get("description", ""),
        "prompt": workflow.get("prompt", ""),
        "nodes": workflow.get("nodes", []),
        "edges": workflow.get("edges", []),
    }
    payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _iso_from_ts(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def _preview_payload(preview: WorkflowPreview) -> dict[str, Any]:
    return {
        "id": preview.id,
        "workflowId": preview.workflow_id,
        "conversationId": preview.conversation_id,
        "baseHash": preview.base_hash,
        "status": preview.status,
        "createdAt": _iso_from_ts(preview.created_at),
        "expiresAt": _iso_from_ts(preview.expires_at),
    }


async def _cleanup_expired(now: float | None = None) -> None:
    current = now or time.time()
    expired = [
        preview_id
        for preview_id, preview in _previews.items()
        if preview.expires_at <= current
    ]
    for preview_id in expired:
        _previews.pop(preview_id, None)


async def create_workflow_preview(
    *,
    workflow_id: str,
    workspace_id: str,
    conversation_id: str | None,
    workflow: dict[str, Any],
    workflow_diff: dict[str, Any],
    tool_calls: list[dict[str, Any]],
    base_workflow: dict[str, Any] | None,
    ttl_seconds: int = PREVIEW_TTL_SECONDS,
) -> dict[str, Any]:
    now = time.time()
    preview = WorkflowPreview(
        id=f"wfp_{uuid4().hex}",
        workflow_id=workflow_id,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        workflow=copy.deepcopy(workflow),
        workflow_diff=copy.deepcopy(workflow_diff or {}),
        tool_calls=copy.deepcopy(tool_calls or []),
        base_hash=workflow_state_hash(base_workflow),
        created_at=now,
        expires_at=now + ttl_seconds,
    )
    async with _preview_lock:
        await _cleanup_expired(now)
        _previews[preview.id] = preview
    logger.info(
        "Workflow preview created: id=%s workflow=%s conversation=%s baseHash=%s diff=%s",
        preview.id,
        workflow_id,
        conversation_id or "-",
        preview.base_hash[:12],
        safe_log_preview(workflow_diff, 800),
    )
    return _preview_payload(preview)


async def get_workflow_preview(preview_id: str) -> WorkflowPreview | None:
    now = time.time()
    async with _preview_lock:
        await _cleanup_expired(now)
        preview = _previews.get(preview_id)
        if not preview or preview.expires_at <= now or preview.status != "pending":
            return None
        return copy.deepcopy(preview)


async def confirm_workflow_preview(
    session: AsyncSession,
    *,
    workflow_id: str,
    workspace_id: str,
    preview_id: str,
    conversation_id: str | None = None,
    fallback_workflow: dict[str, Any] | None = None,
    fallback_workflow_diff: dict[str, Any] | None = None,
    fallback_tool_calls: list[dict[str, Any]] | None = None,
    fallback_base_hash: str | None = None,
) -> dict[str, Any]:
    async with _preview_lock:
        await _cleanup_expired()
        preview = _previews.get(preview_id)
        if preview and preview.status == "confirming":
            raise WorkflowPreviewError("预览正在确认，请勿重复提交")
        if preview and preview.status in {"confirmed", "cancelled"}:
            raise WorkflowPreviewError("预览已被确认或取消")
        if not preview or preview.status != "pending":
            preview = await _restore_preview_from_conversation(
                session,
                workflow_id=workflow_id,
                workspace_id=workspace_id,
                preview_id=preview_id,
                conversation_id=conversation_id,
            )
        if not preview and fallback_workflow:
            preview = await _restore_preview_from_request(
                session,
                workflow_id=workflow_id,
                workspace_id=workspace_id,
                preview_id=preview_id,
                conversation_id=conversation_id,
                workflow=fallback_workflow,
                workflow_diff=fallback_workflow_diff,
                tool_calls=fallback_tool_calls,
                base_hash=fallback_base_hash,
            )
        if not preview:
            raise WorkflowPreviewError("预览不存在或已过期，请重新生成预览")
        if preview.workflow_id != workflow_id:
            raise WorkflowPreviewError("预览不属于当前工作流")
        if preview.workspace_id != workspace_id:
            raise WorkflowPreviewError("预览不属于当前工作区")
        if conversation_id and preview.conversation_id and preview.conversation_id != conversation_id:
            raise WorkflowPreviewError("预览不属于当前会话")

        current_workflow = await workflow_service.get_workflow_db(
            session, workflow_id, tenant_id=workspace_id
        )
        if not current_workflow:
            raise WorkflowPreviewError(f"工作流 {workflow_id} 不存在")
        current_hash = workflow_state_hash(current_workflow)
        if preview.base_hash and current_hash != preview.base_hash:
            raise WorkflowPreviewError("工作流已被其他操作修改，请重新生成预览")

        workflow_to_save = copy.deepcopy(preview.workflow)
        workflow_to_save["id"] = workflow_id
        _validate_preview_workflow(workflow_to_save)
        saved = await workflow_service.save_workflow_db(
            session, workflow_to_save, tenant_id=workspace_id
        )
        # The API transaction has not committed yet. Keep the preview in a
        # non-reentrant state until the caller reports commit success/failure.
        # Removing it here would make a transient commit failure impossible to
        # retry even though no workflow change reached the database.
        preview.status = "confirming"
        _previews[preview_id] = preview

    logger.info(
        "Workflow preview confirmed: id=%s workflow=%s conversation=%s",
        preview_id,
        workflow_id,
        conversation_id or preview.conversation_id or "-",
    )
    return {
        "preview": _preview_payload(preview),
        "workflow": saved,
        "workflowDiff": preview.workflow_diff,
        "toolCalls": preview.tool_calls,
    }


async def finalize_workflow_preview(preview_id: str, *, committed: bool) -> dict[str, Any] | None:
    """Finalize two-phase preview confirmation after the DB transaction ends."""
    async with _preview_lock:
        preview = _previews.get(preview_id)
        if not preview or preview.status != "confirming":
            return None
        if committed:
            preview.status = "confirmed"
        else:
            preview.status = "pending"
        payload = _preview_payload(preview)
    logger.info(
        "Workflow preview confirmation finalized: id=%s committed=%s status=%s",
        preview_id,
        committed,
        payload["status"],
    )
    return payload


async def _restore_preview_from_conversation(
    session: AsyncSession,
    *,
    workflow_id: str,
    workspace_id: str,
    preview_id: str,
    conversation_id: str | None,
) -> WorkflowPreview | None:
    if not conversation_id:
        return None
    result = await session.execute(
        select(ConversationMessage)
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.workflow_id == workflow_id,
            ConversationMessage.role == "assistant",
            Conversation.workspace_id == workspace_id,
        )
        .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
        .with_for_update()
    )
    for message in result.scalars():
        metadata = message.metadata_ or {}
        snapshot = metadata.get("workflowPreviewSnapshot")
        if not isinstance(snapshot, dict) or snapshot.get("id") != preview_id:
            continue
        if snapshot.get("status") != "pending":
            raise WorkflowPreviewError("预览已被确认或取消")
        expires_at = snapshot.get("expiresAt")
        if isinstance(expires_at, str):
            try:
                if datetime.fromisoformat(expires_at.replace("Z", "+00:00")).timestamp() <= time.time():
                    raise WorkflowPreviewError("预览已过期，请重新生成预览")
            except ValueError:
                raise WorkflowPreviewError("预览记录格式无效，请重新生成预览")
        workflow = snapshot.get("workflow")
        if not isinstance(workflow, dict):
            return None
        return WorkflowPreview(
            id=preview_id,
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            workflow=copy.deepcopy(workflow),
            workflow_diff=copy.deepcopy(snapshot.get("workflowDiff") or {}),
            tool_calls=copy.deepcopy(snapshot.get("toolCalls") or []),
            base_hash=str(snapshot.get("baseHash") or ""),
            created_at=time.time(),
            expires_at=time.time() + PREVIEW_TTL_SECONDS,
        )
    return None


async def _restore_preview_from_request(
    session: AsyncSession,
    *,
    workflow_id: str,
    workspace_id: str,
    preview_id: str,
    conversation_id: str | None,
    workflow: dict[str, Any],
    workflow_diff: dict[str, Any] | None,
    tool_calls: list[dict[str, Any]] | None,
    base_hash: str | None,
) -> WorkflowPreview | None:
    # Compatibility recovery for previews created before snapshots were stored.
    # Require that the conversation already contains the issued preview id.
    if not conversation_id or not base_hash:
        return None
    result = await session.execute(
        select(ConversationMessage)
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.workflow_id == workflow_id,
            ConversationMessage.role == "assistant",
            Conversation.workspace_id == workspace_id,
        )
        .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
    )
    issued = any(
        isinstance((message.metadata_ or {}).get("workflowPreview"), dict)
        and (message.metadata_ or {}).get("workflowPreview", {}).get("id") == preview_id
        for message in result.scalars()
    )
    if not issued:
        return None
    return WorkflowPreview(
        id=preview_id,
        workflow_id=workflow_id,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        workflow=copy.deepcopy(workflow),
        workflow_diff=copy.deepcopy(workflow_diff or {}),
        tool_calls=copy.deepcopy(tool_calls or []),
        base_hash=base_hash,
        created_at=time.time(),
        expires_at=time.time() + PREVIEW_TTL_SECONDS,
    )


async def cancel_workflow_preview(
    *,
    workflow_id: str,
    workspace_id: str,
    preview_id: str,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    async with _preview_lock:
        await _cleanup_expired()
        preview = _previews.get(preview_id)
        if not preview or preview.status != "pending":
            raise WorkflowPreviewError("预览不存在或已过期")
        if preview.workflow_id != workflow_id:
            raise WorkflowPreviewError("预览不属于当前工作流")
        if preview.workspace_id != workspace_id:
            raise WorkflowPreviewError("预览不属于当前工作区")
        if conversation_id and preview.conversation_id and preview.conversation_id != conversation_id:
            raise WorkflowPreviewError("预览不属于当前会话")
        preview.status = "cancelled"

    logger.info("Workflow preview cancelled: id=%s workflow=%s", preview_id, workflow_id)
    return {"preview": _preview_payload(preview)}


def _validate_preview_workflow(workflow: dict[str, Any]) -> None:
    try:
        validate_workflow_for_persistence(workflow)
    except WorkflowGateError as exc:
        raise WorkflowPreviewError(str(exc)) from exc
