"""Loop / Iteration 节点处理器。"""

from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import (
    build_node_inputs,
    parse_execution_output,
    parse_list_count,
    render_template,
    resolve_path,
)


class LoopNodeHandler(BaseNodeHandler):
    node_type = "loop"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        loop = config.get("loop")
        if isinstance(loop, dict):
            return await self._execute_container(context, loop)
        list_expr = config.get("listVariable") or config.get("items") or self.upstream(context) or context.user_input
        rendered = list_expr if isinstance(list_expr, str) else str(list_expr)
        count = parse_list_count(rendered)
        context.variables["loopCount"] = count
        return NodeExecutionResult(
            output=f"{context.node['title']}：检测到 {count} 个待处理项，当前按简化模式完成循环。",
            selected_handles={"done"},
            inputs=context.inputs,
            outputs={"count": count, "selectedHandle": "done"},
        )

    async def _execute_container(self, context: NodeExecutionContext, loop: dict[str, Any]) -> NodeExecutionResult:
        body = loop.get("body") or {}
        output_selector = loop.get("outputSelector") or {}
        limit = min(_positive_int(loop.get("maxIterations"), default=10), 100)
        previous = loop.get("initialValue", self.upstream(context) or context.user_input)
        traces: list[dict[str, Any]] = []
        stopped_by = "max_iterations"
        for index in range(limit):
            try:
                trace = await _execute_iteration_body(
                    body=body, output_selector=output_selector, context=context, index=index, item=previous,
                )
            except Exception as exc:
                return NodeExecutionResult(
                    status="failed", output=f"{context.node['title']} loop failed at iteration {index}",
                    selected_handles=set(), inputs=context.inputs,
                    outputs={"result": previous, "iterations": len(traces), "traces": traces}, error=str(exc),
                )
            previous = trace.get("output")
            traces.append(trace)
            if _loop_should_stop(previous, loop.get("stopWhen")):
                stopped_by = "condition"
                break
        context.variables["loop"] = {"result": previous, "iterations": len(traces), "stoppedBy": stopped_by}
        return NodeExecutionResult(
            output=json.dumps(previous, ensure_ascii=False, default=str), selected_handles={"done"},
            inputs=context.inputs,
            outputs={"result": previous, "output": previous, "iterations": len(traces),
                     "stoppedBy": stopped_by, "traces": traces},
        )


class IterationNodeHandler(LoopNodeHandler):
    node_type = "iteration"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        iteration = config.get("iteration")
        if not isinstance(iteration, dict):
            return await super().execute(context)

        items = _resolve_iteration_items(iteration.get("inputSelector"), context)
        items = items[:_positive_int(iteration.get("iterationLimit"), default=len(items) or 1)]
        parallelism = min(_positive_int(iteration.get("parallelism"), default=1), max(len(items), 1))
        error_strategy = str(iteration.get("errorStrategy") or "fail_fast")
        body = iteration.get("body") or {}
        output_selector = iteration.get("outputSelector") or {}

        async def run_item(index: int, item: Any) -> dict[str, Any]:
            try:
                return await _execute_iteration_body(
                    body=body, output_selector=output_selector, context=context, index=index, item=item,
                )
            except Exception as exc:
                return {"index": index, "status": "failed", "error": str(exc), "steps": []}

        semaphore = asyncio.Semaphore(parallelism)

        async def bounded(index: int, item: Any) -> dict[str, Any]:
            async with semaphore:
                return await run_item(index, item)

        # asyncio.gather preserves the input order regardless of completion order.
        traces = await asyncio.gather(*(bounded(index, item) for index, item in enumerate(items)))
        failed = [trace for trace in traces if trace.get("status") == "failed"]
        if failed and error_strategy != "continue_on_error":
            first = failed[0]
            return NodeExecutionResult(
                status="failed",
                output=f"{context.node['title']} iteration failed at item {first.get('index')}",
                selected_handles=set(),
                inputs=context.inputs,
                outputs={"items": [], "traces": traces, "succeeded": len(items) - len(failed), "failed": len(failed)},
                error=str(first.get("error") or "iteration body failed"),
            )

        output_items = [trace.get("output") for trace in traces if trace.get("status") == "succeeded"]
        payload = {"items": output_items, "succeeded": len(output_items), "failed": len(failed)}
        context.variables["iteration"] = {"count": len(items), **payload}
        return NodeExecutionResult(
            output=json.dumps(payload, ensure_ascii=False),
            selected_handles={"output"},
            inputs=context.inputs,
            outputs={**payload, "traces": traces},
        )


def _resolve_iteration_items(selector: Any, context: NodeExecutionContext) -> list[Any]:
    if isinstance(selector, list):
        return selector
    if not isinstance(selector, str) or not selector.strip():
        return []
    candidate = selector.strip()
    if candidate.startswith("{{") and candidate.endswith("}}"):
        path = candidate[2:-2].strip()
        values: dict[str, Any] = {"input": context.user_input, "query": context.user_input, **context.variables}
        for node_id, output in context.step_outputs.items():
            parsed = parse_execution_output(output)
            values[node_id] = parsed if isinstance(parsed, dict) else {"output": output}
        resolved = resolve_path(values, path)
    else:
        resolved = render_template(candidate, context.user_input, context.step_outputs, context.variables)
    if isinstance(resolved, list):
        return resolved
    if isinstance(resolved, str):
        parsed = parse_execution_output(resolved)
        if isinstance(parsed, list):
            return parsed
        return [resolved] if resolved else []
    return []


def _positive_int(value: Any, *, default: int) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return max(1, default)


async def _execute_iteration_body(
    *, body: dict[str, Any], output_selector: dict[str, Any], context: NodeExecutionContext, index: int, item: Any,
) -> dict[str, Any]:
    nodes = deepcopy(body.get("nodes") or [])
    edges = deepcopy(body.get("edges") or [])
    entry_node_id = str(body.get("entryNodeId") or "")
    node_by_id = {str(node.get("id") or ""): node for node in nodes}
    if not entry_node_id or entry_node_id not in node_by_id:
        raise ValueError("iteration body entry is invalid")

    incoming: dict[str, list[dict[str, Any]]] = {node_id: [] for node_id in node_by_id}
    outgoing: dict[str, list[dict[str, Any]]] = {node_id: [] for node_id in node_by_id}
    for edge in edges:
        source, target = str(edge.get("source") or ""), str(edge.get("target") or "")
        if source in node_by_id and target in node_by_id:
            outgoing[source].append(edge)
            incoming[target].append(edge)

    order = _topological_body_order(nodes, outgoing, incoming)
    # Imported lazily: the registry imports this handler while it is built.
    from app.core.nodes.registry import create_default_node_registry

    registry = create_default_node_registry()
    local_variables = {
        **context.variables,
        "iteration": {"item": item, "index": index},
        "loop": {"previous": item, "index": index},
    }
    local_outputs: dict[str, str] = {}
    active_edges: set[str] = set()
    steps: list[dict[str, Any]] = []
    local_workflow = {"nodes": nodes, "edges": edges}
    for node in order:
        node_id = str(node["id"])
        if (
            node_id != entry_node_id
            and incoming[node_id]
            and not any(edge.get("id") in active_edges for edge in incoming[node_id])
        ):
            continue
        handler = registry.get(str(node.get("type") or ""))
        if handler is None:
            raise ValueError(f"iteration body handler missing for {node.get('type')}")
        inputs = build_node_inputs(node, local_workflow, context.user_input, local_outputs, local_variables)
        result = await handler.execute(NodeExecutionContext(
            node=node, workflow=local_workflow, user_input=context.user_input, step_outputs=local_outputs,
            variables=local_variables, workspace_id=context.workspace_id, actor_user_id=context.actor_user_id,
            workflow_approval_granted=context.workflow_approval_granted, inputs=inputs,
            model_config=context.model_config, session=context.session,
        ))
        steps.append({"nodeId": node_id, **result.to_step_output()})
        if result.status == "failed":
            raise ValueError(result.error or result.output or f"body node {node_id} failed")
        local_outputs[node_id] = json.dumps(
            {"output": result.output, **(result.outputs or {})}, ensure_ascii=False, default=str
        )
        for edge in outgoing[node_id]:
            handle = edge.get("sourceHandle")
            if result.selected_handles is None or not handle or handle in result.selected_handles:
                active_edges.add(str(edge.get("id") or ""))

    output_node_id = str(output_selector.get("nodeId") or "")
    output_field = str(output_selector.get("output") or "output")
    selected_output = parse_execution_output(local_outputs.get(output_node_id, ""))
    if not isinstance(selected_output, dict) or output_field not in selected_output:
        raise ValueError(f"iteration output {output_node_id}.{output_field} is unavailable")
    return {"index": index, "status": "succeeded", "output": selected_output[output_field], "steps": steps}


def _topological_body_order(
    nodes: list[dict[str, Any]], outgoing: dict[str, list[dict[str, Any]]], incoming: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    node_by_id = {str(node["id"]): node for node in nodes}
    degrees = {node_id: len(incoming[node_id]) for node_id in node_by_id}
    queue = [node_id for node_id, degree in degrees.items() if degree == 0]
    ordered: list[dict[str, Any]] = []
    while queue:
        node_id = queue.pop(0)
        ordered.append(node_by_id[node_id])
        for edge in outgoing[node_id]:
            target = str(edge.get("target") or "")
            degrees[target] -= 1
            if degrees[target] == 0:
                queue.append(target)
    if len(ordered) != len(nodes):
        raise ValueError("iteration body contains a cycle")
    return ordered


def _loop_should_stop(value: Any, condition: Any) -> bool:
    if not isinstance(condition, dict):
        return False
    operator = str(condition.get("operator") or "equals")
    expected = condition.get("value")
    if operator == "equals":
        return value == expected or str(value) == str(expected)
    if operator == "not_equals":
        return value != expected and str(value) != str(expected)
    if operator == "contains":
        return str(expected) in str(value)
    if operator == "truthy":
        return bool(value)
    if operator == "empty":
        return value in (None, "", [], {})
    return False
