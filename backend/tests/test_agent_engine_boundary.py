"""内核边界守卫：全仓生产代码、测试与示例**零** LangGraph/LangChain import。

这是一条**可执行的架构约束**，不是文档约定。

历史形态（Phase 0~3）：上游只允许出现在 ``app/core/agent/engine``，边界层之外
的直连导入数必须是 0。Phase 1b/2/4/5 落地后（2026-11-17，v2.7 部署前置门禁
18/FR-1），上游依赖从 ``pyproject.toml`` 整体摘除，守卫随之**反转**：全仓
（``app/`` + ``tests/`` + ``examples/``）都不得再 import 上游包。

为什么用 AST 而不是 grep：注释、文档字符串、``"langgraph"`` 这样的普通字符串
都不该算违规；只有真正的 ``import`` / ``from ... import`` 才算。

豁免面：``backend/evals/upstream_alignment`` 不在扫描路径内——它是差分基线的
隔离环境（独立 venv + 固定上游版本），那里的上游 import 是对照样本的一部分。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SCAN_ROOTS = (
    BACKEND_ROOT / "app",
    BACKEND_ROOT / "tests",
    BACKEND_ROOT / "examples",
)
UPSTREAM_PACKAGES = ("langchain", "langgraph")


def _upstream_imports(source: str) -> list[str]:
    """返回一个模块里所有指向上游包的导入名（不含相对导入与字符串字面量）。"""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            # level > 0 是相对导入，绝不可能是上游包。
            if node.level == 0 and node.module:
                found.append(node.module)
    return [name for name in found if name.split(".")[0] in UPSTREAM_PACKAGES]


def _violations() -> dict[str, list[str]]:
    result = {}
    for root in SCAN_ROOTS:
        for path in root.rglob("*.py"):
            # utf-8-sig：存量文件里有带 BOM 的，直接 utf-8 读会让 ast.parse 抛
            # 「invalid non-printable character U+FEFF」而把守卫变成误报源。
            names = _upstream_imports(path.read_text(encoding="utf-8-sig"))
            if names:
                result[str(path.relative_to(BACKEND_ROOT))] = sorted(set(names))
    return result


class TestUpstreamBoundary:
    def test_no_upstream_imports_anywhere(self):
        violations = _violations()
        assert violations == {}, (
            "上游 agent 框架（langchain/langgraph）已随 18/FR-1 摘除，"
            f"全仓生产代码、测试与示例都不得再 import。违规点：{violations}"
        )

    def test_wire_module_is_pure_stdlib(self):
        # 报文序列化必须能独立存在：它是唯一决定请求体字节的代码。零上游之后
        # 这条守卫从「防上游回流」升级为「防任何重依赖混入」——wire 只许吃 stdlib。
        source = (BACKEND_ROOT / "app" / "core" / "agent" / "engine" / "wire.py").read_text(
            encoding="utf-8-sig"
        )
        tree = ast.parse(source)
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.append(node.module)
        external = [
            name
            for name in imported
            if name.split(".")[0] not in sys.stdlib_module_names and name != "__future__"
        ]
        assert external == [], f"wire.py 必须保持 stdlib-only，出现外部依赖：{external}"


class TestImportedSymbolsStillWork:
    """内核契约测试：这些符号是自研内核的公共面，必须仍是可用对象。"""

    def test_public_contract_is_importable(self):
        from app.core.agent import engine

        for name in engine.__all__:
            assert getattr(engine, name, None) is not None, f"{name} 未实际导出"

    def test_loop_state_is_still_a_typeddict(self):
        from app.core.agent.engine import LoopState

        # BoundAgentState 继承它并追加字段；若不是 TypedDict，子类化会静默失效。
        assert hasattr(LoopState, "__annotations__")

    def test_suspend_approval_carries_call_id_and_payload(self):
        from app.core.agent.engine import SuspendApproval

        payload = {"call_id": "call-1", "approval_key": "key-1", "tool": "demo"}
        suspended = SuspendApproval(payload)
        # 消费面（native_response / resume_public）读的是 id / value 两个属性：
        # id=call_id，value=挂起负载（审批键与工具入参都在里面）。
        assert suspended.id == "call-1"
        assert suspended.value == payload

    def test_execution_identity_is_none_outside_a_loop(self):
        from app.core.agent.engine import execution_identity

        # 没有循环上下文时必须诚实返回 None，让幂等账本入口显式报错，
        # 而不是伪造一个坐标导致两次不同调用撞到同一个 execution_key。
        assert execution_identity() is None
