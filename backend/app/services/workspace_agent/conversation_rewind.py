"""会话回退的内核联动（模块 02 FR-1，2026-11-21 提前开工）。

裁尾端点删除消息表尾部时，必须把执行内核的 checkpoint 线程同步回拨到同一时点，
否则模型从旧快照恢复，上下文与用户可见消息错位（模块 02 §10.1 实锤缺口）。

时点对齐依据：快照与消息同库同钟（created_at 均为 PG now()），且一条用户消息
先落库、其触发的 run 的快照后写入——"目标用户消息时刻之前的最后一个快照"
恰好是上一轮完成态。回退目标之前无任何快照时整线程清空（回退到会话开头）。

范围口径：持久线程只有 workspace_supervisor 一条（fast-path 子代理是一次性
执行，`subagent.py` 无 thread 持久化；委派子代理的子线程按 call 派生、跨轮
不复用），因此联动只需覆盖 supervisor 线程。

顺序与失败语义：内核回拨先于消息删除的 commit——回拨失败则裁尾整体回滚
（500），宁可不动也不留错位；反之若 commit 失败，上下文已回退而消息未删，
属"反向错位"，重试裁尾即可收敛（回拨幂等）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.agent.framework.host_tools import digest
from app.libs.logging import get_logger
from app.services.agent_native_runtime_resources import agent_native_runtime_resources

logger = get_logger(__name__)

#: 工作台对话的持久线程定义名（GraphRuntime._config 的 definition.name 口径）
SUPERVISOR_THREAD_NAME = "workspace_supervisor"

# ── 产物分级（02/FR-2）：工具副作用按可逆性归类 ─────────────────────────
# 可自动撤销：本会话新建的文件，撤销 = FileService 软删
FILE_AUTO_UNDO_TOOLS = {"file_write"}
# 部分可逆：修改既有对象，撤销需改前内容（tool_calls result 未携带）——清单留痕
# + UI 提示，不提供自动撤销
FILE_PARTIAL_TOOLS = {
    "file_append",
    "file_patch",
    "file_rename",
    "file_move",
    "file_compress",
    "file_decompress",
    "file_manage_sharing",
    "file_create_folder",
    "file_delete",
    "file_fetch",
}
# 可恢复：工作流结构变更，回退依赖执行前创建的 checkpoint（02/FR-2 已补齐
# agent 工具链的 pre-edit checkpoint，与 copilot 链路同语义）
WORKFLOW_REVERT_TOOLS = {"edit_workflow"}
# 其余（run_workflow/browser/知识库写等外部世界副作用）一律不可逆，只留痕
IRREVERSIBLE_TOOLS = {"run_workflow", "run_browser_task", "cancel_browser_task"}


def classify_truncated_tool_call(call: dict[str, Any]) -> dict[str, Any] | None:
    """把一条被删轮次的工具调用归类为产物条目；只读工具返回 None。"""
    tool = str(call.get("tool") or "")
    if tool in FILE_AUTO_UNDO_TOOLS:
        result_data = (call.get("result") or {}).get("data") or {}
        file_id = str(result_data.get("id") or "")
        if not file_id:
            return None
        return {
            "kind": "file",
            "reversible": True,
            "tool": tool,
            "fileId": file_id,
            "name": str(result_data.get("name") or (call.get("arguments") or {}).get("name") or ""),
        }
    if tool in FILE_PARTIAL_TOOLS:
        arguments = call.get("arguments") or {}
        return {
            "kind": "file",
            "reversible": False,
            "tool": tool,
            "fileId": str(arguments.get("file_id") or ""),
            "name": str(arguments.get("name") or arguments.get("file_id") or ""),
        }
    if tool in WORKFLOW_REVERT_TOOLS:
        workflow_id = str((call.get("arguments") or {}).get("workflow_id") or "")
        if not workflow_id:
            return None
        return {"kind": "workflow", "reversible": True, "tool": tool, "workflowId": workflow_id}
    if tool in IRREVERSIBLE_TOOLS:
        return {"kind": "irreversible", "reversible": False, "tool": tool, "summary": ""}
    return None


def collect_artifacts_from_tool_calls(calls: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """把被删轮次的工具调用流归类为产物清单（裁尾响应 + 审计共用结构）。"""
    artifacts: dict[str, list[dict[str, Any]]] = {"files": [], "filesPartial": [], "workflows": [], "irreversible": []}
    seen_files: set[str] = set()
    seen_workflows: set[str] = set()
    for call in calls:
        entry = classify_truncated_tool_call(call)
        if entry is None:
            continue
        kind = entry.pop("kind")
        if entry.get("reversible") is False and kind == "file":
            bucket = "filesPartial"
        else:
            bucket = {"file": "files", "workflow": "workflows", "irreversible": "irreversible"}.get(kind)
            if bucket is None:
                continue
        if bucket == "files":
            if entry["fileId"] in seen_files:
                continue
            seen_files.add(entry["fileId"])
        if bucket == "workflows":
            if entry["workflowId"] in seen_workflows:
                continue
            seen_workflows.add(entry["workflowId"])
        artifacts[bucket].append(entry)
    return artifacts


def supervisor_thread_id(
    workspace_id: str | None, conversation_id: str | None, actor_user_id: str | None
) -> str | None:
    """与 graph_runtime._config 完全同构的 supervisor 线程 id。"""
    if not (workspace_id and conversation_id and actor_user_id):
        return None
    return digest(
        [
            "qianzhi-native-runtime-v1",
            SUPERVISOR_THREAD_NAME,
            workspace_id,
            conversation_id,
            actor_user_id,
        ]
    )


async def rewind_kernel_thread(
    workspace_id: str | None,
    conversation_id: str | None,
    actor_user_id: str | None,
    cutoff: datetime,
) -> dict[str, Any]:
    """把内核线程回拨到 cutoff 之前的最后一个快照，并清理未决审批。

    返回给审计用的摘要：``{"rewound": bool, "checkpointId": str | None,
    "threadDeleted": bool, "skipped": str | None}``。异常向上抛——调用方
    必须把整个裁尾事务回滚，不允许"消息删了、上下文没回"的半程状态。
    """
    thread_id = supervisor_thread_id(workspace_id, conversation_id, actor_user_id)
    if thread_id is None:
        return {"rewound": False, "checkpointId": None, "threadDeleted": False, "skipped": "missing_scope"}
    store = getattr(agent_native_runtime_resources.persistence, "checkpointer", None)
    if store is None:
        return {"rewound": False, "checkpointId": None, "threadDeleted": False, "skipped": "no_checkpointer"}

    latest = await store.latest_snapshot_before(thread_id, cutoff)
    if latest is not None:
        await store.rewind_latest_to(thread_id, latest.checkpoint_id)
        outcome = {"rewound": True, "checkpointId": latest.checkpoint_id, "threadDeleted": False, "skipped": None}
    else:
        await store.delete_thread(thread_id)
        outcome = {"rewound": False, "checkpointId": None, "threadDeleted": True, "skipped": None}
    # 未决挂起必然属于被删除的尾段（挂起轮没有终态回复，用户不可能在其后
    # 再发消息触发更晚的轮）；已决行保留作审批审计。
    await store.delete_undecided_approvals(thread_id)
    logger.info(
        "Kernel thread rewound: conversation=%s rewound=%s checkpoint=%s threadDeleted=%s",
        conversation_id,
        outcome["rewound"],
        outcome["checkpointId"],
        outcome["threadDeleted"],
    )
    return outcome
