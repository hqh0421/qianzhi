"""Code 节点处理器。"""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.services.code_sandbox import CodeSandboxError, run_code_in_sandbox


class CodeNodeHandler(BaseNodeHandler):
    node_type = "code"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        language = str(config.get("language") or "javascript").lower()
        code = str(config.get("code") or "")
        timeout_seconds = self._coerce_timeout_seconds(config.get("timeoutSeconds") or config.get("timeout"))

        if not code.strip():
            return NodeExecutionResult(status="failed", output="未提供代码。", error="代码执行节点必须提供 code 配置。", selected_handles={"error"})

        upstream = self.upstream(context)
        input_data = dict(context.inputs)
        input_data["variables"] = dict(context.variables)

        try:
            sandbox_result = await run_code_in_sandbox(language=language, code=code, input_data=input_data, timeout_seconds=timeout_seconds)
        except CodeSandboxError as exc:
            message = f"代码沙箱执行失败：{exc}"
            return NodeExecutionResult(status="failed", output=message, inputs={**context.inputs, "language": language, "sandboxInput": input_data}, outputs={"result": None, "stdout": "", "error": str(exc)}, error=message, selected_handles={"error"})

        if not sandbox_result.ok:
            message = sandbox_result.error or "代码执行失败"
            return NodeExecutionResult(
                status="failed",
                output=f"## {context.node.get('title', '代码执行')}（{language}）\n\n**错误**:\n```\n{message}\n```",
                inputs={**context.inputs, "language": language, "sandboxInput": input_data},
                outputs={"result": None, "stdout": sandbox_result.stdout, "error": message, "traceback": sandbox_result.traceback},
                error=message, selected_handles={"error"},
            )

        result = sandbox_result.result
        if result is not None:
            context.variables[f"{context.node['id']}_result"] = result

        result_text = json.dumps(result, ensure_ascii=False, indent=2) if isinstance(result, (dict, list)) else "" if result is None else str(result)
        sections = []
        if sandbox_result.stdout:
            sections.append(f"**输出**:\n```\n{sandbox_result.stdout}\n```")
        if result is not None:
            sections.append(f"**返回值**:\n```\n{result_text}\n```")
        output = f"## {context.node.get('title', '代码执行')}（{language} / Docker 沙箱）\n\n" + "\n\n".join(sections) if sections else f"## {context.node.get('title', '代码执行')}（{language} / Docker 沙箱）\n\n执行完成，无输出。"
        return NodeExecutionResult(output=output, inputs={**context.inputs, "language": language, "sandboxInput": input_data}, outputs={"result": result, "stdout": sandbox_result.stdout}, selected_handles={"output"})

    def _coerce_timeout_seconds(self, value):
        try:
            timeout = float(value)
        except (TypeError, ValueError):
            return None
        return timeout if timeout > 0 else None
