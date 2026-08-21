"""工作流 SSE 流式执行端点。

对齐 Sim 的 execution-events 架构：
- 后端逐节点推送 block:started / block:completed / block:error / execution:completed
- 前端 useWorkflowStream hook 接收并实时更新节点着色
"""

import asyncio
import json
import time
from typing import AsyncGenerator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    require_csrf_token,
    require_workspace_capability,
)
from app.core.nodes import create_default_node_registry
from app.core.nodes.utils import build_node_inputs, start_variable_key
from app.db.session_factory import close_session_safely, session_factory
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.workflow import WorkflowRunRequest
from app.services import workflow_service
from app.services.model_service import ModelConfigService
from app.services.workflow_trace_service import build_run_trace_payload

logger = get_logger("api.workflow.stream")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


def _sse_event(event_type: str, data: dict) -> str:
    """格式化为 SSE 事件格式。"""
    payload = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
    return f"data: {payload}\n\n"


async def _resolve_node_model_config(session, node: dict, fallback_model_config, tenant_id: str):
    if node.get("type") not in {"llm", "translate", "router", "evaluator"}:
        return fallback_model_config
    raw_model = (node.get("config") or {}).get("model")
    if isinstance(raw_model, dict):
        raw_model = raw_model.get("id") or raw_model.get("configId") or raw_model.get("modelConfigId")
    if not isinstance(raw_model, str) or not raw_model.strip():
        return fallback_model_config
    selected = await ModelConfigService(session).get_config_by_id(raw_model.strip(), tenant_id, "llm")
    return selected or fallback_model_config


async def _execute_with_streaming(
    session,
    workflow_id: str,
    input_text: str,
    model_config,
    target_node_id: str | None,
    execution_id: str,
    event_queue: asyncio.Queue,
    tenant_id: str,
    actor_user_id: str | None = None,
) -> dict:
    """执行工作流，通过 queue 推送事件。"""
    from app.core.nodes import NodeExecutionContext, NodeExecutionResult
    from app.core.workflow import build_runnable_plan, load_workflow_for_run

    workflow = await load_workflow_for_run(
        workflow_id, session=session, workspace_id=tenant_id
    )
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")

    # Keep the run version tied to the saved definition. Branch-handle repair
    # below is an execution compatibility detail, not a new workflow version.
    source_workflow_hash = workflow_service.workflow_definition_hash(workflow)
    workflow = workflow_service._repair_missing_branch_handles(workflow)

    logger.info(
        "Stream execution workflow loaded: execution=%s workflow=%s name=%s nodes=%d edges=%d target=%s inputLen=%d",
        execution_id,
        workflow_id,
        workflow.get("name"),
        len(workflow.get("nodes", [])),
        len(workflow.get("edges", [])),
        target_node_id or "all",
        len(input_text or ""),
    )
    input_text = input_text or ""
    variables = workflow_service.build_initial_variables(input_text)
    for part in input_text.split("；"):
        if "=" in part:
            k, v = part.split("=", 1)
            variables[k.strip()] = v.strip()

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
    plan = build_runnable_plan(workflow, target_node_id)
    registry = create_default_node_registry()
    step_outputs: dict[str, object] = {}
    steps = []
    active_edge_ids: set[str] = set()
    logger.info(
        "Stream execution plan ready: execution=%s workflow=%s orderedNodes=%s edgeCount=%d",
        execution_id,
        workflow_id,
        [node.get("id") for node in plan.nodes],
        len(plan.edges),
    )

    for i, node in enumerate(plan.nodes):
        node_id = node["id"]
        node_title = node["title"]

        if not workflow_service._node_should_run(node_id, node, plan.incoming_edges, active_edge_ids):
            logger.info(
                "Stream node skipped: execution=%s workflow=%s node=%s title=%s type=%s activeEdges=%s",
                execution_id,
                workflow_id,
                node_id,
                node_title,
                node.get("type"),
                sorted(active_edge_ids),
            )
            steps.append({
                "nodeId": node_id, "title": node_title, "type": node["type"],
                "status": "skipped", "output": "未命中当前执行路径，节点已跳过。",
                "inputs": {}, "outputs": {}, "error": "", "durationMs": 0,
                "executionOrder": i,
            })
            continue

        # block:started
        await event_queue.put(_sse_event("block:started", {
            "executionId": execution_id, "blockId": node_id,
            "blockName": node_title, "blockType": node["type"],
            "executionOrder": i,
        }))

        handler = registry.get(node["type"])
        if not handler:
            raise ValueError(f"节点 {node_title} 的类型 {node['type']} 暂无后端执行器。")

        upstream_node_ids = [e["source"] for e in plan.incoming_edges.get(node_id, [])]
        downstream_node_ids = [e["target"] for e in plan.outgoing_edges.get(node_id, [])]
        logger.info(
            "Stream node start: execution=%s workflow=%s order=%d/%d node=%s title=%s type=%s upstream=%s downstream=%s",
            execution_id,
            workflow_id,
            i + 1,
            len(plan.nodes),
            node_id,
            node_title,
            node.get("type"),
            upstream_node_ids,
            downstream_node_ids,
        )
        execution_workflow = {**workflow, "nodes": plan.nodes, "edges": plan.edges}
        node_inputs = build_node_inputs(
            node=node,
            workflow=execution_workflow,
            user_input=input_text,
            step_outputs=step_outputs,
            variables=variables,
        )
        node_model_config = await _resolve_node_model_config(session, node, model_config, tenant_id)
        context = NodeExecutionContext(
            node=node, workflow=execution_workflow, user_input=input_text,
            step_outputs=step_outputs, variables=variables,
            inputs=node_inputs, model_config=node_model_config, session=session,
            workspace_id=tenant_id,
            actor_user_id=actor_user_id,
        )
        step_started_at = time.time()
        step_started_at_iso = workflow_service._current_node_time_iso()
        timeout_seconds = workflow_service._node_timeout_seconds(node)
        retry_count = workflow_service._node_retry_count(node)
        attempt_count = retry_count + 1
        last_error = ""

        for attempt in range(1, attempt_count + 1):
            try:
                node_result = await asyncio.wait_for(handler.execute(context), timeout=timeout_seconds)
                if node_result.status != "failed" or attempt == attempt_count:
                    break
                last_error = node_result.error or node_result.output or "节点执行失败。"
                logger.warning(
                    "Stream node attempt failed: execution=%s workflow=%s node=%s attempt=%d/%d status=%s error=%s",
                    execution_id,
                    workflow_id,
                    node_id,
                    attempt,
                    attempt_count,
                    node_result.status,
                    safe_log_preview(last_error),
                )
            except asyncio.TimeoutError:
                timeout_label = workflow_service._format_timeout_seconds(timeout_seconds)
                last_error = f"节点「{node_title}」执行超时：超过 {timeout_label} 秒未完成。"
                node_result = NodeExecutionResult(
                    status="failed", output=last_error,
                    inputs={**node_inputs, "timeoutSeconds": timeout_seconds, "attempt": attempt, "maxAttempts": attempt_count},
                )
                logger.warning(
                    "Stream node timeout: execution=%s workflow=%s node=%s attempt=%d/%d timeoutSeconds=%s",
                    execution_id,
                    workflow_id,
                    node_id,
                    attempt,
                    attempt_count,
                    timeout_seconds,
                )
            except Exception as exc:
                last_error = str(exc)
                node_result = NodeExecutionResult(
                    status="failed", output=last_error,
                    inputs={**node_inputs, "attempt": attempt, "maxAttempts": attempt_count},
                )
                logger.exception(
                    "Stream node exception: execution=%s workflow=%s node=%s attempt=%d/%d",
                    execution_id,
                    workflow_id,
                    node_id,
                    attempt,
                    attempt_count,
                )
            if attempt < attempt_count:
                await asyncio.sleep(workflow_service._node_retry_delay_ms(node) / 1000)

        step_duration_ms = int((time.time() - step_started_at) * 1000)
        result = node_result.to_step_output()
        output = result["output"]
        step_inputs = workflow_service._visible_step_inputs(result.get("inputs")) or workflow_service._visible_step_inputs(node_inputs)
        step_outputs_structured = result.get("outputs", {})
        step_tokens = workflow_service._step_token_count(result)

        # 存储结构化输出为 JSON，使 render_template 能解析 node.field 路径
        extra_fields = {k: v for k, v in (step_outputs_structured or {}).items()
                        if k not in ("output", "selectedHandles") and v not in (None, "", [], {})}
        if extra_fields:
            import json as _json
            step_outputs[node_id] = _json.dumps(step_outputs_structured, ensure_ascii=False, default=str)
        else:
            step_outputs[node_id] = output

        if node_result.status == "failed":
            error_msg = str(output) if output else last_error or "节点执行失败"
            active_edge_ids.add(f"__fail__:{node_id}")
            logger.warning(
                "Stream node failed: execution=%s workflow=%s node=%s durationMs=%d error=%s inputs=%s outputs=%s",
                execution_id,
                workflow_id,
                node_id,
                step_duration_ms,
                safe_log_preview(error_msg),
                safe_log_preview(result.get("inputs", {})),
                safe_log_preview(result.get("outputs", {})),
            )
            steps.append({
                "nodeId": node_id, "title": node_title, "type": node["type"],
                "status": "failed", "output": "", "inputs": step_inputs,
                "outputs": step_outputs_structured, "error": error_msg, "durationMs": step_duration_ms,
                "tokens": step_tokens,
                "inputTokens": workflow_service._coerce_int(step_outputs_structured.get("inputTokens")) if isinstance(step_outputs_structured, dict) else 0,
                "outputTokens": workflow_service._coerce_int(step_outputs_structured.get("outputTokens")) if isinstance(step_outputs_structured, dict) else 0,
                "startedAt": step_started_at_iso,
                "executionOrder": i,
                "selectedHandles": sorted(result["selectedHandles"]) if result.get("selectedHandles") else [],
            })
            await event_queue.put(_sse_event("block:error", {
                "executionId": execution_id, "blockId": node_id,
                "blockName": node_title, "blockType": node["type"],
                "error": error_msg, "durationMs": step_duration_ms, "executionOrder": i,
            }))
            break

        workflow_service._activate_outgoing_edges(
            node_id,
            plan.outgoing_edges,
            active_edge_ids,
            result.get("selectedHandles"),
        )

        steps.append({
            "nodeId": node_id, "title": node_title, "type": node["type"],
            "status": "succeeded", "output": str(output)[:3000], "inputs": step_inputs,
            "outputs": step_outputs_structured,
            "durationMs": step_duration_ms,
            "tokens": step_tokens,
            "inputTokens": workflow_service._coerce_int(step_outputs_structured.get("inputTokens")) if isinstance(step_outputs_structured, dict) else 0,
            "outputTokens": workflow_service._coerce_int(step_outputs_structured.get("outputTokens")) if isinstance(step_outputs_structured, dict) else 0,
            "startedAt": step_started_at_iso,
            "executionOrder": i,
            "selectedHandles": sorted(result["selectedHandles"]) if result.get("selectedHandles") else [],
        })
        logger.info(
            "Stream node done: execution=%s workflow=%s node=%s status=%s durationMs=%d selectedHandles=%s output=%s",
            execution_id,
            workflow_id,
            node_id,
            node_result.status,
            step_duration_ms,
            sorted(result["selectedHandles"]) if result.get("selectedHandles") else [],
            safe_log_preview(output),
        )
        await event_queue.put(_sse_event("block:completed", {
            "executionId": execution_id, "blockId": node_id,
            "blockName": node_title, "blockType": node["type"],
            "output": str(output)[:200], "durationMs": step_duration_ms, "executionOrder": i,
        }))

    final_status = "succeeded" if steps and all(s["status"] != "failed" for s in steps) else "failed"
    total_tokens = sum(s.get("tokens", 0) for s in steps)
    total_duration_ms = sum(s.get("durationMs", 0) for s in steps)
    logger.info(
        "Stream execution finished: execution=%s workflow=%s status=%s steps=%d durationMs=%d output=%s",
        execution_id,
        workflow_id,
        final_status,
        len(steps),
        total_duration_ms,
        safe_log_preview(steps[-1].get("output", "") if steps else ""),
    )

    return {
        "id": execution_id,
        "workflowId": workflow_id,
        "workflowName": workflow.get("name", ""),
        "workflowHash": source_workflow_hash,
        "targetNodeId": target_node_id or "",
        "status": final_status,
        "input": input_text,
        "output": steps[-1].get("output", "") if steps else "",
        "model": model_config.model if model_config else "mock",
        "tokens": total_tokens,
        "durationMs": total_duration_ms,
        "createdAt": workflow_service._current_node_time_iso(),
        "steps": steps,
        **build_run_trace_payload(
            steps,
            input_text,
            steps[-1].get("output", "") if steps else "",
            final_status,
            total_duration_ms,
            model_config.model if model_config else "mock",
            total_tokens,
        ),
    }


async def _stream_workflow_events(
    request: WorkflowRunRequest,
    tenant_id: str,
    actor_user_id: str | None = None,
) -> AsyncGenerator[str, None]:
    """生成器：包装工作流执行，通过 queue 中转 SSE 事件。"""
    execution_id = f"exec_{int(time.time() * 1000)}"
    start_time = time.time()
    event_queue: asyncio.Queue[str | None] = asyncio.Queue()
    input_text = request.input or (
        json.dumps(request.inputs, ensure_ascii=False, default=str) if request.inputs else ""
    )

    async def _producer():
        """在后台线程执行工作流，通过 queue 推送事件。"""
        config = None
        session = session_factory.create_session()
        try:
            service = ModelConfigService(session)
            config = await service.get_config(workspace_id=tenant_id)
            await session.commit()
            if config:
                logger.info(
                    "Stream model config loaded: execution=%s provider=%s model=%s",
                    execution_id,
                    config.provider_id,
                    config.model,
                )
            else:
                logger.info("Stream model config missing: execution=%s using fallback/mock", execution_id)
        except Exception:
            await session.rollback()
            logger.exception("Stream model config load failed: execution=%s", execution_id)
        finally:
            await close_session_safely(session)

        session = session_factory.create_session()
        try:
            async def _publish_run_event(event_type: str, payload: dict) -> None:
                event_names = {
                    "node_started": "block:started",
                    "node_completed": "block:completed",
                    "node_failed": "block:error",
                    "node_skipped": "block:skipped",
                }
                await event_queue.put(_sse_event(event_names[event_type], {
                    "executionId": execution_id,
                    "blockId": payload.get("nodeId"),
                    "blockName": payload.get("title"),
                    "blockType": payload.get("type"),
                    "executionOrder": payload.get("executionOrder", 0),
                    "status": payload.get("status"),
                    "output": payload.get("output", ""),
                    "error": payload.get("error", ""),
                    "durationMs": payload.get("durationMs", 0),
                    "step": payload,
                }))

            result = await workflow_service.run_workflow(
                request.workflow_id,
                input_text,
                workspace_id=tenant_id,
                model_config=config,
                session=session,
                target_node_id=request.node_id,
                workflow_snapshot=request.workflow_snapshot if request.node_id else None,
                pinned_step_outputs=request.pinned_step_outputs if request.node_id else None,
                actor_user_id=actor_user_id,
                run_id=execution_id,
                event_callback=_publish_run_event,
                input_variables=request.inputs,
            )
            await session.commit()
            duration_ms = int((time.time() - start_time) * 1000)
            await event_queue.put(_sse_event("execution:completed", {
                "executionId": execution_id, "workflowId": request.workflow_id,
                "workflowName": result.get("workflowName", ""),
                "status": result.get("status", "succeeded"),
                "success": result.get("status") in {"succeeded", "completed"},
                "output": result.get("output"), "duration": duration_ms,
                "model": result.get("model", ""),
                "tokens": result.get("tokens", 0),
                "createdAt": result.get("createdAt", ""),
                "steps": result.get("steps", []),
                "traceSpans": result.get("traceSpans", []),
                "traceSummary": result.get("traceSummary", {}),
                "approvalId": result.get("approvalId"),
                "approvalStatus": result.get("approvalStatus"),
                "approvalRequest": result.get("approvalRequest"),
            }))
        except asyncio.CancelledError:
            # A client stop/disconnect cancels this producer task. Persist the
            # terminal state with the same ID announced in execution:started
            # so logs remain truthful after the browser is refreshed.
            try:
                await asyncio.shield(workflow_service.record_cancelled_workflow_run(
                    session=session,
                    run_id=execution_id,
                    workflow_id=request.workflow_id,
                    workspace_id=tenant_id,
                    input_text=input_text,
                    actor_user_id=actor_user_id,
                    duration_ms=int((time.time() - start_time) * 1000),
                ))
                await asyncio.shield(session.commit())
            except Exception:
                logger.exception("Failed to persist cancelled workflow run: execution=%s", execution_id)
            raise
        except Exception as e:
            logger.exception(
                "Stream execution failed: execution=%s workflow=%s durationMs=%d",
                execution_id,
                request.workflow_id,
                int((time.time() - start_time) * 1000),
            )
            await event_queue.put(_sse_event("execution:error", {
                "executionId": execution_id, "workflowId": request.workflow_id,
                "error": str(e), "duration": int((time.time() - start_time) * 1000),
            }))
        finally:
            await close_session_safely(session)
            await event_queue.put(None)  # 信号：结束

    # 启动后台生产者
    producer_task = asyncio.create_task(_producer())

    # 发送 execution:started
    yield _sse_event("execution:started", {
        "executionId": execution_id,
        "workflowId": request.workflow_id,
        "startTime": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
    })

    # 从 queue 消费事件
    try:
        while True:
            event = await event_queue.get()
            if event is None:
                break
            yield event
    except asyncio.CancelledError:
        producer_task.cancel()
        raise
    finally:
        if not producer_task.done():
            producer_task.cancel()
        try:
            await producer_task
        except asyncio.CancelledError:
            pass
        # 清理本次执行产生的临时文件
        # TODO: 目前会删除所有临时文件，需要改为只删除本次执行创建的文件
        # try:
        #     from app.services.object_storage_service import ObjectStorageService
        #     storage = ObjectStorageService()
        #     from app.services.object_storage_service import build_workspace_object_prefix
        #     objects = await asyncio.to_thread(
        #         storage.client.list_objects, storage.bucket,
        #         prefix=build_workspace_object_prefix(workspace_id, "temp"),
        #     )
        #     for obj in objects:
        #         await storage.delete_object(obj.object_name)
        # except Exception:
        #     logger.warning("清理临时文件失败: execution=%s", execution_id)

    yield "data: [DONE]\n\n"


@router.post("/run/stream")
async def run_workflow_stream(
    body: WorkflowRunRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("workflow.run")),
    _csrf: None = Depends(require_csrf_token),
):
    """SSE 流式执行工作流。"""
    logger.info("POST /workflows/run/stream workflowId=%s inputKeys=%s", body.workflow_id, sorted(body.inputs))
    return StreamingResponse(
        _stream_workflow_events(body, context.workspace_id, context.user.id if context.user else None),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
