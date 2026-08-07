"""Schema 定义（对齐 Sim types.ts EditWorkflowOperation）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.model import BaseSchema


class EditWorkflowOperation(BaseModel):
    """操作定义（对齐 Sim types.ts）。

    只用 snake_case，不生成 camelCase alias，避免 LLM 混淆。
    _coerce_operations 负责在校验前把 LLM 的非标格式转为 snake_case。
    """
    model_config = ConfigDict(populate_by_name=True)

    operation_type: str = Field(
        description="要执行的操作类型",
    )
    block_id: str = Field(
        description="操作对应的节点 ID；新增操作时为新节点期望使用的 ID。",
    )
    params: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Parameters for the operation (optional).\n"
            'For add: {"type": "llm", "name": "节点名称", "config": {"systemPrompt": "系统提示词"}}\n'
            'For an integration tool node: {"type": "tool", "name": "发送 Gmail 邮件", "config": {"tool": "gmail_send_message", "payload": {"to": ["recipient@example.com"], "subject": "测试 Gmail 邮件", "bodyText": "当前时间：{{current_time.datetime}}\\n测试 Gmail 邮件发送"}}}. The exact tool name and fields must come from load_tool_detail; connection credentials never belong in config.\n'
            'For add/edit data flow: {"dataBindings": [{"sourceNodeId": "upstream_id", "sourceOutput": "output", "targetField": "body.customer.email"}]}. dataBindings is independent from connections and may only reference an upstream node.\n'
            'For edit: {"config": {"temperature": 0.5}} or {"connections": {"source": ["downstream_node_id"]}}\n'
            'connections 对齐 Sim，用于声明当前节点的出边：{"sourceHandle": ["targetNodeId"]} 表示从当前节点的 sourceHandle 出口连到 targetNodeId\n'
            '单出口节点用 "source"，多出口节点用对应的 handle ID：\n'
            '  - loop 节点: "item"（循环体）、"done"（循环结束）\n'
            '  - condition 节点: 使用 _targetBranches 中定义的分支 ID（如 "true"/"false" 或自定义 "咨询"/"投诉"/"其他"）\n'
            '  - 复杂格式: [{"block": "nodeId", "sourceHandle": "handleName"}]\n'
            '【重要】condition 节点多分支连线示例：\n'
            '  1. 创建 condition 节点时，在 config.ifElseConfig._targetBranches 定义分支：[{"id":"咨询","name":"咨询"},{"id":"投诉","name":"投诉"},{"id":"其他","name":"其他"}]\n'
            '  2. condition 节点本身用 connections 声明每个分支连到哪个下游：{"咨询": ["consult_node"]} 或 {"其他": ["fallback_node"]}\n'
            '  3. 每个分支都必须有对应的下游节点连线，否则会产生孤儿节点\n'
            "For delete: omit params entirely (none needed)\n"
            'For insert_into_subflow: {"nodeIds": ["node1", "node2"], "subflowBlockId": "subflow_block_id"}\n'
            'For extract_from_subflow: {"subflowBlockId": "subflow_block_id"}'
        ),
    )

    @field_validator('operation_type')
    @classmethod
    def validate_operation_type(cls, v: str) -> str:
        valid_types = {
            "add", "edit", "delete",
            "insert_into_subflow", "extract_from_subflow",
        }
        if v not in valid_types:
            raise ValueError(f"operation_type must be one of {valid_types}, got '{v}'")
        return v


class EditWorkflowInput(BaseSchema):
    workflow_id: str = Field(description="要编辑的工作流 ID。")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="由运行时注入的工作区 ID。")
    operations: list[EditWorkflowOperation] = Field(
        description="编辑操作数组",
    )
    dry_run: bool = Field(
        default=False,
        alias="dryRun",
        description="为 true 时仅预览变更，不实际应用。",
    )

    @model_validator(mode="before")
    @classmethod
    def _coerce_ops_before_validate(cls, values: dict[str, Any]) -> dict[str, Any]:
        """pydantic 校验前自动解析 LLM 发送的非标 operations 格式。"""
        raw = values.get("operations")
        if raw is None:
            return values
        from app.core.agent.tools.edit_workflow.executor import _coerce_operations
        values["operations"] = _coerce_operations(raw)
        return values


# 扁平 schema 常量（对齐 Sim tool-catalog-v1.ts），供 build_openai_tool_schemas 使用
# pydantic 自动的 $defs + $ref 对 LLM 不友好，这里手动定义传给 LLM 的 schema
EDIT_WORKFLOW_FLAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "operations": {
            "type": "array",
            "description": "Array of edit operations",
            "items": {
                "type": "object",
                "properties": {
                    "operation_type": {
                        "type": "string",
                        "description": "Type of operation to perform",
                        "enum": [
                            "add", "edit", "delete",
                            "insert_into_subflow", "extract_from_subflow",
                        ],
                    },
                    "block_id": {
                        "type": "string",
                        "description": "Block ID for the operation. For add operations, this will be the desired ID for the new block.",
                    },
                    "params": {
                        "type": ["object", "null"],
                        "description": (
                            "Parameters for the operation (optional).\n"
                            'For add: {"type": "llm", "name": "节点名称", "config": {"systemPrompt": "系统提示词"}}\n'
                            'For an integration tool node: {"type": "tool", "name": "发送 Gmail 邮件", "config": {"tool": "gmail_send_message", "payload": {"to": ["recipient@example.com"], "subject": "测试 Gmail 邮件", "bodyText": "当前时间：{{current_time.datetime}}\\n测试 Gmail 邮件发送"}}}. The exact tool name and fields must come from load_tool_detail; connection credentials never belong in config.\n'
                            'For add/edit data flow: {"dataBindings": [{"sourceNodeId": "upstream_id", "sourceOutput": "output", "targetField": "body.customer.email"}]}. dataBindings is independent from connections and may only reference an upstream node.\n'
                            'For edit: {"config": {"temperature": 0.5}} or {"connections": {"source": ["downstream_node_id"]}}\n'
                            'connections.source = 当前节点的单出口下游节点列表，边方向: 当前节点 → target\n'
                            '多出口节点请在当前节点上使用 {"true": ["target_id"]} / {"false": [...]} / {"item": [...]} / {"done": [...]}，或 [{"block": "...", "handle": "target"}]\n'
                            'condition 节点必须使用 config.ifElseConfig，并对齐 Dify IF_ELSE schema：{"_targetBranches":[{"id":"true","name":"IF"},{"id":"false","name":"ELSE"}],"logical_operator":"and","cases":[{"case_id":"true","logical_operator":"and","conditions":[{"id":"condition-1","variable_selector":["start","query"],"comparison_operator":"contains","value":"xxx"}]}]}\n'
                            "For delete: omit params entirely (none needed)\n"
                            'For insert_into_subflow: {"nodeIds": ["node1", "node2"], "subflowBlockId": "subflow_block_id"} - Insert nodes into a subflow block\n'
                            'For extract_from_subflow: {"subflowBlockId": "subflow_block_id"} - Extract all nodes from a subflow block back to the main workflow'
                        ),
                    },
                },
                "required": ["operation_type", "block_id"],
            },
        },
    },
    "required": ["operations"],
}


# ── Skipped Item Types（对齐 Sim types.ts SkippedItemType）─────

DEFERRED_SKIPPED_TYPES = frozenset({"invalid_edge_target"})


def _is_deferred_skipped(item: dict[str, Any]) -> bool:
    return item.get("type") in DEFERRED_SKIPPED_TYPES
