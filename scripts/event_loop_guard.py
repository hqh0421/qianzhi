"""事件循环同步阻塞守卫（v3.0.1 P6）：CI 第五道——防同步重操作回潮。

审计依据：docs/tech/platform/EVENT_LOOP_BLOCKING_AUDIT.md。协程模型下事件
循环内同步重操作会冻结全实例并发（审计 A1/A2/A3 实锤）。本守卫用 AST 静态
扫描 backend/app 全量：**async 函数体内**出现同步重操作调用即违规：

* ``time.sleep(...)``
* ``subprocess.run / subprocess.check_output / subprocess.call / check_call``
* ``requests.*``（同步 HTTP 客户端）

豁免：行内注释 ``# event-loop-guard: allow``（豁免必须写明理由，审计留痕）。
正确修法是 ``asyncio.to_thread``（仓内先例：cached_embedding / knowledge 下载
路径）或原生 async 客户端；子进程用 ``asyncio.create_subprocess_exec``。

用法：python scripts/event_loop_guard.py [root]  （默认 backend/app）
退出码：违规 > 0 → 1（ci-gate 第五道 fail-closed）。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ALLOW_MARKER = "event-loop-guard: allow"

#: 触发守卫的同步调用（模块路径 → 函数名前缀匹配）
BLOCKED_CALLS: dict[str, set[str]] = {
    "time": {"sleep"},
    "subprocess": {"run", "check_output", "check_call", "call"},
    # 同步 HTTP 客户端：精确方法族（不能用 *——局部变量名撞 requests 会误伤，
    # 如 requests.append() 列表收集）
    "requests": {"get", "post", "put", "delete", "patch", "head", "options", "request", "Session"},
}


def _is_blocked_call(node: ast.Call) -> str | None:
    """返回违规调用的展示名（非违规返回 None）。"""
    func = node.func
    parts: list[str] = []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        parts.append(func.id)
    parts.reverse()
    if len(parts) < 2:
        return None
    module, name = parts[0], parts[-1]
    allowed = BLOCKED_CALLS.get(module)
    if not allowed:
        return None
    if "*" in allowed or name in allowed:
        return f"{module}.{name}"
    return None


def _has_allow_marker(node: ast.AST, source_lines: list[str]) -> bool:
    """调用点所在行（或其装饰器/上方紧邻行）带豁免标记即放行。"""
    line_no = getattr(node, "lineno", 0)
    for index in range(max(0, line_no - 3), min(len(source_lines), line_no)):
        if ALLOW_MARKER in source_lines[index]:
            return True
    return False


class _AsyncBlockerVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, source: str):
        self.path = path
        self.source_lines = source.splitlines()
        self.violations: list[str] = []
        self._async_depth = 0

    def _visit_function(self, node: ast.AST, is_async: bool) -> None:
        if is_async:
            self._async_depth += 1
            self.generic_visit(node)
            self._async_depth -= 1
        else:
            self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node, is_async=True)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node, is_async=False)

    def visit_Call(self, node: ast.Call) -> None:
        if self._async_depth > 0:
            blocked = _is_blocked_call(node)
            if blocked and not _has_allow_marker(node, self.source_lines):
                self.violations.append(
                    f"{self.path}:{node.lineno} async 体内同步重操作 {blocked}()"
                    f"（修法：asyncio.to_thread / 原生 async 客户端；"
                    f"确需豁免加行内注释 {ALLOW_MARKER} + 理由）"
                )
        self.generic_visit(node)


def scan(root: Path) -> list[str]:
    violations: list[str] = []
    for path in sorted(root.rglob("*.py")):
        try:
            source = path.read_text(encoding="utf-8-sig")  # utf-8-sig 剥 BOM（存量 __init__ 有 BOM 头）
        except (OSError, UnicodeDecodeError):
            continue
        if "async def" not in source:
            continue  # 无协程文件不解析（快路径）
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as exc:
            violations.append(f"{path}: 语法解析失败 {exc}")
            continue
        visitor = _AsyncBlockerVisitor(path, source)
        visitor.visit(tree)
        violations.extend(visitor.violations)
    return violations


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "app"
    violations = scan(root)
    if violations:
        print(f"== event-loop guard: {len(violations)} violation(s) ==")
        for item in violations:
            print(f"  {item}")
        return 1
    print("== event-loop guard: clean ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
