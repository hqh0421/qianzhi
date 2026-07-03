"""统一工作流编辑工具（完全对齐 Sim 的 edit_workflow 架构）。

对齐 Sim 的 engine.ts / operations.ts / builders.ts / lint.ts：
- 单工具 batch operations 模式
- 操作排序：delete → disconnect → extract → add → edit → connect → validate → insert
- Deferred connections（前向引用延迟连线）
- Pending connections（跨批次前向引用持久化到 block.data）
- DAG 校验 + lint 报告
- 完整的 skipped items 机制

子模块拆分：
- schemas.py    — Schema 定义 + 扁平 schema 常量
- helpers.py    — 通用辅助函数
- builders.py   — 节点/边构建器 + handle 规范化 + ID 规范化
- operations.py — 操作处理器（add/edit/delete/connect/disconnect/validate/subflow）
- engine.py     — 核心引擎（applyOperations、pendingConnections）
- validation.py — 增强校验层（冲突检测、配置校验）
- lint.py       — Lint 检查 + Diff
- executor.py   — LLM 防御层 + 工具执行器
"""

from .executor import _edit_workflow_executor
from .schemas import EDIT_WORKFLOW_FLAT_SCHEMA, EditWorkflowInput

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry


def register_edit_workflow_tool(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="edit_workflow",
            title="编辑工作流",
            description=(
                "通过批量操作编辑工作流。支持的操作类型：\n"
                "- add：新增节点，可通过 connections 参数自动连线\n"
                "- edit：更新节点配置/名称/类型/位置，可通过 connections 替换出边\n"
                "- delete：删除节点及关联连线\n"
                "- connect：显式创建一条边，直接连接两个节点\n"
                "- disconnect：显式删除一条边\n"
                "- validate：校验工作流 DAG 结构，不修改工作流\n"
                "- insert_into_subflow：将节点移入 subflow 块\n"
                "- extract_from_subflow：从 subflow 块提取节点回到主 workflow\n"
                "操作按 delete → disconnect → extract → add → edit → connect → validate → insert 顺序执行。"
            ),
            category="workflow",
            input_model=EditWorkflowInput,
            executor=_edit_workflow_executor,
        )
    )
