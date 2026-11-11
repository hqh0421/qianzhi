"""内核边界守卫：LangGraph/LangChain 只允许出现在 ``app.core.agent.engine``。

这是一条**可执行的架构约束**，不是文档约定。目的：让「去 LangGraph」这件事
始终是一个可度量的数字——边界层之外的直连导入数必须是 0。否则每加一个功能就会
悄悄多一个上游耦合点，等到真要替换内核时才发现拆不动。

为什么用 AST 而不是 grep：注释、文档字符串、``"langgraph"`` 这样的普通字符串
都不该算违规；只有真正的 ``import`` / ``from ... import`` 才算。
"""

from __future__ import annotations

import ast
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
ENGINE_ROOT = APP_ROOT / "core" / "agent" / "engine"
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
    for path in APP_ROOT.rglob("*.py"):
        if ENGINE_ROOT in path.parents:
            continue
        # utf-8-sig：存量文件里有带 BOM 的，直接 utf-8 读会让 ast.parse 抛
        # 「invalid non-printable character U+FEFF」而把守卫变成误报源。
        names = _upstream_imports(path.read_text(encoding="utf-8-sig"))
        if names:
            result[str(path.relative_to(APP_ROOT))] = sorted(set(names))
    return result


class TestUpstreamBoundary:
    def test_no_direct_upstream_imports_outside_engine(self):
        violations = _violations()
        assert violations == {}, (
            "LangGraph/LangChain 只能在 app/core/agent/engine 里出现；"
            f"请改为从 app.core.agent.engine 导入。违规点：{violations}"
        )

    def test_wire_module_is_pure_stdlib(self):
        # 报文序列化必须能独立存在：它是唯一决定请求体字节的代码，一旦回头引用
        # 上游工具，Phase 3 自研循环时就会被拖住，也失去"随时可搬走"的价值。
        source = (ENGINE_ROOT / "wire.py").read_text(encoding="utf-8-sig")
        assert _upstream_imports(source) == []

    def test_engine_is_the_only_place_that_knows_upstream_names(self):
        # 反向断言：边界层必须真的还在承载上游。如果这条挂了，说明上游可能已经被
        # 摘掉——那时应删除本测试并更新 engine 文档里的阶段表，而不是放着烂掉。
        engine_sources = "\n".join(
            path.read_text(encoding="utf-8-sig") for path in ENGINE_ROOT.glob("*.py")
        )
        assert _upstream_imports(engine_sources), "边界层已不再依赖上游，请同步更新迁移阶段表"


class TestImportedSymbolsStillWork:
    """边界层是「改名字 + 收口」，不是空壳：这些符号必须仍是可用对象。"""

    def test_public_contract_is_importable(self):
        from app.core.agent import engine

        for name in engine.__all__:
            assert getattr(engine, name, None) is not None, f"{name} 未实际导出"

    def test_loop_state_is_still_a_typeddict(self):
        from app.core.agent.engine import LoopState

        # BoundAgentState 继承它并追加字段；若不是 TypedDict，子类化会静默失效。
        assert hasattr(LoopState, "__annotations__")

    def test_graph_command_supports_update_and_resume(self):
        from app.core.agent.engine import GraphCommand

        assert GraphCommand(update={"messages": []}).update == {"messages": []}
        assert GraphCommand(resume={"x": "approve"}).resume == {"x": "approve"}

    def test_execution_identity_is_none_outside_a_graph(self):
        from app.core.agent.engine import execution_identity

        # 没有图上下文时必须诚实返回 None，让幂等账本入口显式报错，
        # 而不是伪造一个坐标导致两次不同调用撞到同一个 execution_key。
        assert execution_identity() is None
