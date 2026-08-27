"""Calculator 节点处理器。

安全说明(2026-08-27 安全审计修复):
历史实现使用 ``eval(expression, {"__builtins__": {}}, safe_math)``,
``__builtins__={}`` 并非沙箱——可通过 ``().__class__.__bases__[0].__subclasses__()``
等 dunder 链取回 ``os`` 模块实现任意代码执行(见 security-tests/v1/poc1)。
现改为 AST 白名单求值:仅允许数字常量、四则运算/幂/取模、一元正负号,
以及白名单内的数学函数与常数 ``pi``/``e``。属性访问、下标、推导式、
名称查找(除 pi/e)、关键字参数等语法一律拒绝。
"""

from __future__ import annotations

import ast
import math
import operator

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template

_ALLOWED_BINOPS: dict[type[ast.operator], object] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_ALLOWED_UNARYOPS: dict[type[ast.unaryop], object] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_ALLOWED_FUNCTIONS: dict[str, object] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "ceil": math.ceil,
    "floor": math.floor,
    "factorial": math.factorial,
    "gcd": math.gcd,
    "radians": math.radians,
    "degrees": math.degrees,
}

_ALLOWED_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}

# 限制幂运算指数,防止 10**99999999 一类的大数 DoS。
_MAX_POW_EXPONENT = 1_000
_MAX_EXPRESSION_LENGTH = 2_000


class UnsafeExpressionError(ValueError):
    """表达式包含白名单之外的语法或数值。"""


def _eval_node(node: ast.AST) -> int | float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise UnsafeExpressionError("仅允许数字常量")
        return node.value
    if isinstance(node, ast.BinOp):
        op = _ALLOWED_BINOPS.get(type(node.op))
        if op is None:
            raise UnsafeExpressionError(f"不支持的运算符: {type(node.op).__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow):
            if isinstance(right, (int, float)) and abs(right) > _MAX_POW_EXPONENT:
                raise UnsafeExpressionError("幂指数过大")
        return op(left, right)  # type: ignore[operator]
    if isinstance(node, ast.UnaryOp):
        op = _ALLOWED_UNARYOPS.get(type(node.op))
        if op is None:
            raise UnsafeExpressionError(f"不支持的一元运算符: {type(node.op).__name__}")
        return op(_eval_node(node.operand))  # type: ignore[operator]
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise UnsafeExpressionError("仅允许白名单函数的普通调用")
        func = _ALLOWED_FUNCTIONS.get(node.func.id)
        if func is None:
            raise UnsafeExpressionError(f"不允许的函数: {node.func.id}")
        args = [_eval_node(arg) for arg in node.args]
        return func(*args)  # type: ignore[operator]
    if isinstance(node, ast.Name):
        constant = _ALLOWED_CONSTANTS.get(node.id)
        if constant is None:
            raise UnsafeExpressionError(f"不允许的名称: {node.id}")
        return constant
    raise UnsafeExpressionError(f"不允许的语法: {type(node).__name__}")


def safe_eval_expression(expression: str) -> int | float:
    """白名单求值。任何属性访问/下标/推导式/名称查找都会抛 UnsafeExpressionError。"""
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise UnsafeExpressionError("表达式过长")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise UnsafeExpressionError(f"表达式语法错误: {exc.msg}") from exc
    return _eval_node(tree)


class CalculatorNodeHandler(BaseNodeHandler):
    node_type = "calculator"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        expression = render_template(config.get("expression", ""), context.user_input, context.step_outputs, context.variables)

        if not expression:
            return NodeExecutionResult(status="failed", output="未提供表达式", error="计算器节点必须提供数学表达式")

        try:
            result = safe_eval_expression(expression)
            result_str = f"{result:.6g}" if isinstance(result, float) else str(result)
            output = f"## {context.node['title']}\n\n**表达式**: `{expression}`\n\n**结果**: `{result_str}`"
            context.variables[f"{context.node['id']}_result"] = result
            return NodeExecutionResult(output=output, outputs={"expression": expression, "result": result})
        except ZeroDivisionError:
            error = f"除零错误：{expression}"
            return NodeExecutionResult(status="failed", output=error, error=error)
        except UnsafeExpressionError as exc:
            error = f"表达式不被允许：{expression} -> {exc}"
            return NodeExecutionResult(status="failed", output=error, error=error)
        except Exception as exc:
            error = f"计算失败：{expression} -> {type(exc).__name__}: {str(exc)[:100]}"
            return NodeExecutionResult(status="failed", output=error, error=error)
