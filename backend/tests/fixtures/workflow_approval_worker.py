"""Durable approval 重启演练的共享夹具与子进程入口（V30-WP-03-5 AC2，v3.0）。

两种用法：

* 作为模块导入：真 PG 门禁与离线端到端共用审批流程快照 ``APPROVAL_SNAPSHOT`` 与计数处理器
  ``recording_registry``（按节点记录 started/finished——验证「审批前已完成步骤不重跑」）；
* 作为子进程入口 ``python tests/fixtures/workflow_approval_worker.py <role>``：重启演练里的独立
  进程，进程内状态互不相通、只经 PostgreSQL 交换状态——

  - ``run``：一个 worker 进程（认领一个可认领行并执行；到审批节点即落库释放后退出）；
  - ``approve``：一个 API 进程（受理批准：清唤醒点重新入队，不执行工作流）。

连接参数经 stdin 传入 JSON（DSN 不进命令行）；结果以 ``@@REPORT@@`` 前缀的单行 JSON 写 stdout
（应用日志也走 stdout，调用方按前缀取行）。
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

REPORT_PREFIX = "@@REPORT@@"

#: start → step_a → review（human_approval）→ step_c → end
APPROVAL_SNAPSHOT = {
    "id": "wf-approval",
    "name": "ApprovalDrill",
    "nodes": [
        {"id": "start", "type": "start", "title": "开始", "config": {}, "enabled": True},
        {"id": "step_a", "type": "template", "title": "A", "config": {"template": "A-done"}, "enabled": True},
        {
            "id": "review",
            "type": "human_approval",
            "title": "发布确认",
            "config": {"title": "确认发布", "message": "确认后将生成正式结果。"},
            "enabled": True,
        },
        {"id": "step_c", "type": "template", "title": "C",
         "config": {"template": "C:{{step_a.result}}"}, "enabled": True},
        {"id": "end", "type": "end", "title": "结束", "config": {"outputs": []}, "enabled": True},
    ],
    "edges": [
        {"id": "e1", "source": "start", "target": "step_a"},
        {"id": "e2", "source": "step_a", "target": "review"},
        {"id": "e3", "source": "review", "target": "step_c"},
        {"id": "e4", "source": "step_c", "target": "end"},
    ],
    "settings": {},
}

#: 审批前完成的步骤 / 审批后执行的步骤
STEPS_BEFORE_APPROVAL = ["start", "step_a"]
STEPS_AFTER_APPROVAL = ["review", "step_c", "end"]


class RecordingHandler:
    """真实处理器外包一层计数：按节点记录 started/finished（不改变执行语义）。"""

    def __init__(self, node_type: str, inner, log: dict):
        self.node_type = node_type
        self._inner = inner
        self._log = log

    def __getattr__(self, name):
        return getattr(self._inner, name)

    async def execute(self, context):
        node_id = context.node["id"]
        self._log.setdefault("started", []).append(node_id)
        result = await self._inner.execute(context)
        self._log.setdefault("finished", []).append(node_id)
        return result


def recording_registry(log: dict):
    from app.core.nodes.registry import create_default_node_registry

    registry = create_default_node_registry()
    for node_type in ("start", "template", "end", "human_approval"):
        registry.register(RecordingHandler(node_type, registry.get(node_type), log))
    return registry


def approval_payload() -> dict:
    """队列 payload（与 API 入队写入的形状一致；执行输入以快照内定义为准）。"""
    return {
        "inputText": "hello",
        "inputVariables": {},
        "targetNodeId": "",
        "pinnedStepOutputs": {},
        "workflowSnapshot": APPROVAL_SNAPSHOT,
        "invocationSource": "queued",
        "actorUserId": "u-1",
        "workflowId": "wf-approval",
    }


class _Factory:
    def __init__(self, maker):
        self._maker = maker

    def create_session(self):
        return self._maker()


async def _no_model_config(session, workspace):
    return None


async def _run_worker(request: dict) -> dict:
    """worker 进程片段：认领目标 run 并执行一次（到审批节点即落库释放）。"""
    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository
    from app.repositories.workflow_run_repository import WorkflowRunRepository
    from app.services import workflow_service
    from app.workers import workflow_worker as worker

    run_id = request["runId"]
    workspace_id = request["workspaceId"]
    maker = request["_maker"]
    worker.session_factory = _Factory(maker)
    worker.INSTANCE_ID = request["instance"]
    worker._load_model_config = _no_model_config
    log: dict = {}
    workflow_service.create_default_node_registry = lambda: recording_registry(log)
    report: dict = {"role": "run", "pid": os.getpid(), "instance": request["instance"]}
    async with maker() as session:
        repo = WorkflowRunQueueRepository(session)
        claimed = [row for row in await repo.claim(lease_owner=request["instance"]) if row.run_id == run_id]
        report["claimed"] = bool(claimed)
        if not claimed:
            await session.commit()
            return report
        payload = dict(claimed[0].payload)
        report["fencingToken"] = claimed[0].fencing_token
        await session.commit()
    await worker._execute_claimed(run_id, workspace_id, payload, workflow_id=request["workflowId"])
    async with maker() as session:
        row = await WorkflowRunQueueRepository(session).get(run_id, workspace_id=workspace_id)
        run = await WorkflowRunRepository(session).get(run_id, tenant_id=workspace_id)
        report.update(
            queueStatus=row.status, wakeAt=row.wake_at, attempt=row.attempt,
            runStatus=run.status, approvalStatus=run.approval_status, approvalId=run.approval_id,
        )
    report["started"] = log.get("started", [])
    report["finished"] = log.get("finished", [])
    return report


async def _approve(request: dict) -> dict:
    """API 进程片段：受理批准（清唤醒点重新入队；不执行工作流）。"""
    from app.repositories.workflow_run_repository import WorkflowRunRepository
    from app.services import workflow_service

    run_id = request["runId"]
    maker = request["_maker"]
    async with maker() as session:
        run = await WorkflowRunRepository(session).get(run_id, tenant_id=request["workspaceId"])
        result = await workflow_service.resume_workflow_run(
            session=session,
            run_id=run_id,
            workspace_id=request["workspaceId"],
            actor_user_id=request["actorUserId"],
            approval_id=run.approval_id,
            decision=request.get("decision", "approve"),
        )
        await session.commit()
    return {
        "role": "approve",
        "pid": os.getpid(),
        "runStatus": result["status"],
        "approvalStatus": result["approvalStatus"],
    }


async def _surface_tick(request: dict) -> dict:
    """Run one bounded batch in the queue gate's private schema (no listener or daemon)."""
    import re

    from app.workers import workflow_worker as worker

    if not re.fullmatch(r"qz_wfq_[a-f0-9]{32}", request["searchPath"]):
        raise ValueError("The surface drill requires a dedicated queue test schema")
    worker.session_factory = _Factory(request["_maker"])
    worker.INSTANCE_ID = request["instance"]
    worker._CLAIM_BATCH = 2
    worker._CONCURRENCY = 1
    claimed = await worker.run_worker_tick()
    return {"pid": os.getpid(), "instance": worker.INSTANCE_ID, "claimed": claimed}



async def _recovery_tick(request: dict) -> dict:
    """Real worker tick with process exit immediately before the first executor call."""
    import re

    from app.services import workflow_service
    from app.workers import workflow_worker as worker

    if not re.fullmatch(r"qz_wfq_[a-f0-9]{32}", request["searchPath"]):
        raise ValueError("The recovery drill requires a dedicated queue test schema")
    worker.session_factory = _Factory(request["_maker"])
    worker.INSTANCE_ID = request["instance"]
    worker._CLAIM_BATCH = 1
    worker._CONCURRENCY = 1
    log: dict = {}
    worker._load_model_config = _no_model_config
    workflow_service.create_default_node_registry = lambda: recording_registry(log)
    if request.get("crashBeforeExecution"):
        worker._LEASE_TTL_SECONDS = 3

        async def crash_after_claim(run_id, workspace_id, payload, *, workflow_id=None):
            if run_id != request["runId"] or workspace_id != request["workspaceId"] or workflow_id != "wf-matrix":
                raise AssertionError("Unexpected claim in recovery fixture")
            # run_worker_tick already committed the claim, but no node has started.
            os._exit(74)

        worker._execute_claimed = crash_after_claim
    claimed = await worker.run_worker_tick()
    return {"pid": os.getpid(), "claimed": claimed, "started": log.get("started", []),
            "finished": log.get("finished", [])}

ROLES = {"run": _run_worker, "approve": _approve, "surface-tick": _surface_tick, "recovery-tick": _recovery_tick}


async def main() -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    request = json.loads(sys.stdin.read())
    engine = create_async_engine(
        request["url"],
        connect_args={
            "timeout": 5,
            "prepared_statement_cache_size": 0,
            "server_settings": {"search_path": request["searchPath"]},
        },
    )
    request["_maker"] = async_sessionmaker(engine, expire_on_commit=False)
    try:
        report = await ROLES[sys.argv[1]](request)
    finally:
        await engine.dispose()
    print(REPORT_PREFIX + json.dumps(report, ensure_ascii=False, default=str), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
