"""Calculator 节点处理器。"""

from __future__ import annotations

import math

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template


class CalculatorNodeHandler(BaseNodeHandler):
    node_type = "calculator"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        expression = render_template(config.get("expression", ""), context.user_input, context.step_outputs, context.variables)

        if not expression:
            return NodeExecutionResult(status="failed", output="未提供表达式", error="计算器节点必须提供数学表达式")

        safe_math = {
            "abs": abs, "round": round, "min": min, "max": max, "sum": sum,
            "pow": pow, "int": int, "float": float,
            "pi": math.pi, "e": math.e,
            "sqrt": math.sqrt, "log": math.log, "log10": math.log10, "log2": math.log2,
            "sin": math.sin, "cos": math.cos, "tan": math.tan,
            "asin": math.asin, "acos": math.acos, "atan": math.atan,
            "ceil": math.ceil, "floor": math.floor,
            "factorial": math.factorial, "gcd": math.gcd,
            "radians": math.radians, "degrees": math.degrees,
        }

        try:
            result = eval(expression, {"__builtins__": {}}, safe_math)
            result_str = f"{result:.6g}" if isinstance(result, float) else str(result)
            output = f"## {context.node['title']}\n\n**表达式**: `{expression}`\n\n**结果**: `{result_str}`"
            context.variables[f"{context.node['id']}_result"] = result
            return NodeExecutionResult(output=output, outputs={"expression": expression, "result": result})
        except ZeroDivisionError:
            error = f"除零错误：{expression}"
            return NodeExecutionResult(status="failed", output=error, error=error)
        except Exception as exc:
            error = f"计算失败：{expression} -> {type(exc).__name__}: {str(exc)[:100]}"
            return NodeExecutionResult(status="failed", output=error, error=error)
